package com.openrec.example.web.service;

import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.stream.Collectors;

import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;

import com.openrec.client.RecClient;
import com.openrec.example.web.model.ScoredId;
import com.openrec.example.web.support.Ids;
import com.openrec.proto.JsonRes;
import com.openrec.proto.JsonReq;
import com.openrec.proto.biz.recommend.RecommendationContext;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.core.ParameterizedTypeReference;
import org.springframework.http.HttpEntity;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpMethod;
import org.springframework.http.HttpStatus;
import org.springframework.web.client.RestTemplate;
import org.springframework.web.server.ResponseStatusException;
import com.openrec.proto.ProtoCode;
import com.openrec.proto.biz.recommend.RecommendReq;
import com.openrec.proto.biz.recommend.RecommendRes;
import com.openrec.proto.model.Item;
import com.openrec.proto.model.ScoreResult;

import lombok.extern.slf4j.Slf4j;

/**
 * The personalized tabs, served by rec-server through the sdk.
 * <p>
 * "Guess you like" sends no triggers, so {@code userTrigger} derives them from the user's recent
 * clicks in Redis — which is exactly why feedback reported from the page changes this tab on the
 * next request. "Related" additionally passes the item being viewed as an explicit trigger.
 */
@Slf4j
@Service
public class RecommendService {

    @Autowired
    private RecClient recClient;

    @Value("${rec.server.endpoint}")
    private String endpoint;

    @Value("${rec.server.serving-graph-token:openrec-serving-graph-token-change-me}")
    private String token;

    private final RestTemplate http = new RestTemplate();

    public record Page(List<ScoredId> ids, RecommendationContext context) {}

    public Page fetch(String scene, String user, int size, String trigger, String runtime, String id,
        Integer revision, String group) {
        RecommendReq req = buildReq(scene, user, size, trigger, runtime);
        if (id == null) {
            return page(recClient.recommend(req));
        }
        if (!RecommendationContext.isValidAbId(id) || revision == null || runtime != null || trigger != null
            || group != null && !group.matches("[AB]")) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "invalid experiment selection");
        }
        String url = endpoint + "/internal/serving-graph/experience?ab_id=" + id + "&revision=" + revision
            + (group == null ? "" : "&group_id=" + group);
        HttpHeaders headers = new HttpHeaders();
        headers.set("X-OpenRec-Token", token);
        try {
            JsonRes<RecommendRes<Item>> result = http.exchange(url, HttpMethod.POST,
                new HttpEntity<>(new JsonReq<>(req), headers),
                new ParameterizedTypeReference<JsonRes<RecommendRes<Item>>>() {}).getBody();
            Page page = page(result);
            if (page.context() == null || !"preview".equals(page.context().getSource())) {
                throw new IllegalArgumentException("preview unavailable");
            }
            return page;
        } catch (RuntimeException error) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "refresh experiment list");
        }
    }

    private RecommendReq buildReq(String scene, String userId, int size, String triggerItemId,
        String experiment) {
        RecommendReq req = new RecommendReq();
        req.setScene(scene);
        req.setUserId(userId);
        req.setSize(size);
        // an unlogged visitor would only have this; sent for completeness
        req.setDeviceId("openrec-web");
        req.setType("click");
        if (triggerItemId != null && !triggerItemId.isEmpty()) {
            req.setItemIds(Collections.singletonList(triggerItemId));
        }
        Map<String, Object> params = new HashMap<>();
        params.put("placement", triggerItemId == null ? "guess" : "related");
        if (experiment != null && !experiment.isBlank()) {
            params.put("ab", experiment);
        }
        req.setParams(params);
        return req;
    }

    private Page page(JsonRes<RecommendRes<Item>> res) {
        if (res == null || res.getCode() != ProtoCode.SUCCESS || !res.isStatus() || res.getData() == null) {
            throw new ResponseStatusException(HttpStatus.BAD_GATEWAY, "recommendation failed");
        }
        List<ScoreResult> results = res.getData().getResults();
        if (results == null) {
            return new Page(List.of(), res.getData().getContext());
        }
        return new Page(results.stream().map(result -> {
            result.setId(Ids.unquote(result.getId()));
            return ScoredId.from(result, null);
        }).collect(Collectors.toList()), res.getData().getContext());
    }
}
