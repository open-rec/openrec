package com.openrec.example.web.service;

import java.time.Duration;
import java.util.List;
import java.util.Set;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.stereotype.Service;
import org.springframework.web.client.RestClient;

import com.openrec.example.web.model.ScoredId;

/** Read serving aliases through rec-server. Direct tabs apply their own exposure filter. */
@Service
public class RecallTableService {
    private record Row(String id, double score) {}
    private record Preview(int code, List<Row> data) {}

    private final RestClient client;

    public RecallTableService(@Value("${rec.server.endpoint}") String endpoint,
        @Value("${rec.server.serving-graph-token}") String token) {
        SimpleClientHttpRequestFactory factory = new SimpleClientHttpRequestFactory();
        factory.setConnectTimeout(Duration.ofSeconds(2));
        factory.setReadTimeout(Duration.ofSeconds(5));
        client = RestClient.builder().baseUrl(endpoint).requestFactory(factory)
            .defaultHeader("X-OpenRec-Token", token).build();
    }

    public List<ScoredId> hot(String scene, int size, Set<String> exclude) {
        return topN("hot", scene, size, exclude);
    }

    public List<ScoredId> fresh(String scene, int size, Set<String> exclude) {
        return topN("new", scene, size, exclude);
    }

    private List<ScoredId> topN(String channel, String scene, int size, Set<String> exclude) {
        Set<String> seen = exclude == null ? Set.of() : exclude;
        long fetch = Math.min(10000L, (long)size + seen.size());
        Preview result = client.get().uri("/internal/serving-graph/recall/{channel}?scene={scene}&size={size}",
            channel, scene, fetch).retrieve().body(Preview.class);
        if (result == null || result.code() != 200 || result.data() == null) {
            throw new IllegalStateException("unable to read " + channel + " recall table");
        }
        return result.data().stream().filter(row -> !seen.contains(row.id())).limit(size)
            .map(row -> new ScoredId(row.id(), row.score(), channel)).toList();
    }
}
