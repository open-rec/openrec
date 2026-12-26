package com.openrec.example.web;

import static org.assertj.core.api.Assertions.assertThat;

import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.Set;
import java.util.concurrent.CopyOnWriteArrayList;

import org.junit.jupiter.api.Test;

import com.openrec.example.web.model.ScoredId;
import com.openrec.example.web.service.RecallTableService;
import com.sun.net.httpserver.HttpServer;

class RecallTableServiceTest {

    @Test
    void directTabsUseAuthenticatedPreviewAndReplaceSeenItems() throws Exception {
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        List<String> requests = new CopyOnWriteArrayList<>();
        server.createContext("/internal/serving-graph/recall/", exchange -> {
            try (exchange) {
                requests.add(exchange.getRequestURI() + " " + exchange.getRequestHeaders().getFirst("X-OpenRec-Token"));
                byte[] body = """
                    {"code":200,"status":true,"data":[{"id":"seen","score":3},{"id":"next","score":2}]}
                    """.getBytes(StandardCharsets.UTF_8);
                exchange.getResponseHeaders().add("Content-Type", "application/json");
                exchange.sendResponseHeaders(200, body.length);
                exchange.getResponseBody().write(body);
            }
        });
        server.start();
        try {
            var service = new RecallTableService("http://127.0.0.1:" + server.getAddress().getPort(), "test-token");
            assertThat(service.hot("home", 1, Set.of("seen"))).containsExactly(new ScoredId("next", 2, "hot"));
            assertThat(service.fresh("home", 1, Set.of())).containsExactly(new ScoredId("seen", 3, "new"));
            assertThat(requests).containsExactly(
                "/internal/serving-graph/recall/hot?scene=home&size=2 test-token",
                "/internal/serving-graph/recall/new?scene=home&size=1 test-token");
        } finally {
            server.stop(0);
        }
    }
}
