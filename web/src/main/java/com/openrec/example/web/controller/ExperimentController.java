package com.openrec.example.web.controller;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Map;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpEntity;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpMethod;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.client.RestTemplate;

/** Exposes enabled rec-server experiments to the demo without leaking the management token. */
@RestController
@RequestMapping("/api")
public class ExperimentController {

    @Value("${rec.server.endpoint}")
    private String recServerEndpoint;

    @Value("${rec.server.serving-graph-token:openrec-serving-graph-token-change-me}")
    private String servingGraphToken;

    private final RestTemplate restTemplate = new RestTemplate();

    @GetMapping("/experiments")
    @SuppressWarnings("unchecked")
    public Map<String, Object> experiments() {
        try {
            HttpHeaders headers = new HttpHeaders();
            headers.set("X-OpenRec-Token", servingGraphToken);
            ResponseEntity<Map> response = restTemplate.exchange(
                recServerEndpoint + "/internal/serving-graph", HttpMethod.GET,
                new HttpEntity<>(headers), Map.class);
            Map<String, Object> envelope = response.getBody();
            Map<String, Object> data = envelope == null ? null : (Map<String, Object>) envelope.get("data");
            Map<String, Object> all = data == null ? null : (Map<String, Object>) data.get("experiments");
            List<String> enabled = new ArrayList<>();
            if (all != null) {
                all.forEach((name, raw) -> {
                    if (raw instanceof Map && Boolean.TRUE.equals(((Map<?, ?>) raw).get("enabled"))) {
                        enabled.add(name);
                    }
                });
            }
            if (!enabled.contains("default")) enabled.add("default");
            Collections.sort(enabled);
            Map<?, ?> catalog = restTemplate.exchange(recServerEndpoint + "/internal/serving-graph/plans",
                HttpMethod.GET, new HttpEntity<>(headers), Map.class).getBody();
            List<Map<String, Object>> active = new ArrayList<>();
            if (catalog != null && catalog.get("data") instanceof Map<?, ?> snapshot
                && snapshot.get("plans") instanceof List<?> plans) {
                for (Object raw : plans) {
                    if (raw instanceof Map<?, ?> plan && Boolean.FALSE.equals(plan.get("promoted"))) {
                        active.add(Map.of("ab_id", plan.get("ab_id"), "name", plan.get("name"),
                            "revision", plan.get("revision"), "scene", plan.get("scene"),
                            "placement", plan.get("placement"), "groups", List.of("A", "B")));
                    }
                }
            }
            active.sort(java.util.Comparator.comparing(p -> p.get("ab_id").toString()));
            return Map.of("experiments", enabled, "activeExperiments", active, "available", true);
        } catch (RuntimeException error) {
            return Map.of("experiments", List.of("default"), "activeExperiments", List.of(), "available", false);
        }
    }
}
