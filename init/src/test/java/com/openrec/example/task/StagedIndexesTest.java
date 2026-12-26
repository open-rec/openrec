package com.openrec.example.task;

import co.elastic.clients.elasticsearch.ElasticsearchClient;
import co.elastic.clients.json.jackson.JacksonJsonpMapper;
import co.elastic.clients.transport.rest_client.RestClientTransport;
import com.sun.net.httpserver.HttpServer;
import org.apache.http.HttpHost;
import org.elasticsearch.client.RestClient;
import org.junit.Test;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

import static org.junit.Assert.*;

/** Exercise the real ES client and inspect all mutations against a local HTTP stub. */
public class StagedIndexesTest {
    @Test
    public void failedValidationDiscardsOnlyDraftsAndSuccessfulLoadSwitchesOnce() throws Exception {
        List<String> requests = Collections.synchronizedList(new ArrayList<>());
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/", exchange -> {
            String path = exchange.getRequestURI().getPath();
            boolean head = "HEAD".equals(exchange.getRequestMethod());
            requests.add(exchange.getRequestMethod() + " " + path + " "
                + new String(exchange.getRequestBody().readAllBytes(), StandardCharsets.UTF_8));
            String shards = "\"_shards\":{\"total\":1,\"successful\":1,\"failed\":0}";
            String body = "{\"acknowledged\":true}";
            if (path.endsWith("/_count")) {
                body = "{\"count\":1," + shards + "}";
            } else if (path.endsWith("/_refresh")) {
                body = "{" + shards + "}";
            } else if (path.startsWith("/_alias/")) {
                body = "{\"live\":{\"aliases\":{\"home\":{}}}}";
            } else if (path.endsWith("/_block/write")) {
                body = "{\"acknowledged\":true,\"shards_acknowledged\":true,\"indices\":[]}";
            } else if ("PUT".equals(exchange.getRequestMethod())) {
                body = "{\"index\":\"draft\",\"acknowledged\":true,\"shards_acknowledged\":true}";
            }
            exchange.getResponseHeaders().add("X-Elastic-Product", "Elasticsearch");
            exchange.getResponseHeaders().add("Content-Type", "application/json");
            byte[] bytes = body.getBytes(StandardCharsets.UTF_8);
            exchange.sendResponseHeaders(200, head ? -1 : bytes.length);
            if (!head) {
                exchange.getResponseBody().write(bytes);
            }
            exchange.close();
        });
        server.start();
        try (RestClientTransport transport = new RestClientTransport(
                RestClient.builder(new HttpHost("127.0.0.1", server.getAddress().getPort())).build(),
                new JacksonJsonpMapper())) {
            ElasticsearchClient client = new ElasticsearchClient(transport);
            try (StagedIndexes staged = new StagedIndexes(client)) {
                staged.create("draft", "{}");
                staged.validate("home", "draft", 2);
                fail("incorrect count must fail");
            } catch (IllegalStateException expected) {
                assertTrue(expected.getMessage().contains("count mismatch"));
            }
            assertTrue(requests.stream().anyMatch(r -> r.startsWith("DELETE /draft ")));
            assertFalse(requests.stream().anyMatch(r -> r.contains("/_aliases") || r.contains("DELETE /live")));
            requests.clear();
            try (StagedIndexes staged = new StagedIndexes(client)) {
                staged.create("draft", "{}");
                staged.validate("home", "draft", 1);
                staged.activate();
            }
            assertFalse(requests.stream().anyMatch(r -> r.startsWith("DELETE")));
            assertEquals(1L, requests.stream().filter(r -> r.startsWith("POST /_aliases ")).count());
            String update = requests.get(requests.size() - 1);
            assertTrue(update.contains("\"remove\"") && update.contains("\"live\""));
            assertTrue(update.contains("\"add\"") && update.contains("\"draft\""));
        } finally {
            server.stop(0);
        }
    }
}
