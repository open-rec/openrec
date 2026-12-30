package com.openrec.example.web;

import static org.assertj.core.api.Assertions.assertThat;

import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.concurrent.atomic.AtomicReference;

import org.junit.jupiter.api.Test;
import org.springframework.test.util.ReflectionTestUtils;

import com.openrec.client.RecClient;
import com.openrec.example.web.service.FeedbackService;
import com.sun.net.httpserver.HttpServer;

class FeedbackServiceTest {
    @Test
    void singleAndBatchFeedbackRequireAnExplicitAcknowledgement() throws Exception {
        var reply = new AtomicReference<String>();
        var server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/api/push/event", exchange -> {
            try (exchange) {
                exchange.getRequestBody().readAllBytes();
                byte[] body = reply.get().getBytes(StandardCharsets.UTF_8);
                exchange.sendResponseHeaders(200, body.length);
                exchange.getResponseBody().write(body);
            }
        });
        server.start();
        try {
            var service = new FeedbackService();
            var client = new RecClient("http://127.0.0.1:" + server.getAddress().getPort());
            ReflectionTestUtils.setField(service, "recClient", client);
            for (String response : List.of("{}", "{\"code\":200,\"status\":false}",
                    "{\"code\":400,\"status\":true}")) {
                reply.set(response);
                assertThat(service.report("u", "i", "home", "click", "1", null)).isFalse();
                assertThat(service.reportBatch("u", "home", List.of("i"), "expose")).isFalse();
            }
            reply.set("{\"code\":200,\"status\":true,\"data\":null}");
            assertThat(service.report("u", "i", "home", "click", "1", null)).isTrue();
            assertThat(service.reportBatch("u", "home", List.of("i"), "expose")).isTrue();
        } finally {
            server.stop(0);
        }
    }
}
