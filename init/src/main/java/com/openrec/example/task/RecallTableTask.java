package com.openrec.example.task;

import co.elastic.clients.elasticsearch.ElasticsearchClient;
import co.elastic.clients.elasticsearch.core.BulkRequest;
import lombok.extern.slf4j.Slf4j;
import org.apache.commons.csv.CSVFormat;
import org.apache.commons.csv.CSVRecord;
import java.io.IOException;
import java.io.Reader;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.time.LocalDate;
import java.time.ZoneOffset;
import java.time.format.DateTimeFormatter;
import java.util.*;
import com.openrec.example.InitContext;
import java.nio.file.Path;

@Slf4j
public final class RecallTableTask implements InitTask {
    private final String kind;
    private final String relativePath;

    public RecallTableTask(String kind, String relativePath) {
        this.kind = kind;
        this.relativePath = relativePath;
    }
    private static final String RECALL_INDEX = "{\n" +
            "  \"mappings\": {\"properties\": {\n" +
            "    \"scene\": {\"type\": \"keyword\"},\n" +
            "    \"item\": {\"type\": \"keyword\"},\n" +
            "    \"left_item\": {\"type\": \"keyword\"},\n" +
    "    \"right_item\": {\"type\": \"keyword\"},\n" +
            "    \"user\": {\"type\": \"keyword\"},\n" +
            "    \"left_user\": {\"type\": \"keyword\"},\n" +
            "    \"right_user\": {\"type\": \"keyword\"},\n" +
            "    \"score\": {\"type\": \"double\"},\n" +
            "    \"publish_time\": {\"type\": \"long\"}\n" +
            "  }}\n" +
            "}";


    @Override
    public String name() {
        return "es-recall-" + kind;
    }

    @Override
    public List<Path> inputs(InitContext context) {
        return List.of(context.model(relativePath));
    }

    static Map<String, Long> replayPublicationTimes(Path items, long epoch) throws IOException {
        if (epoch <= 0 || epoch >= 10_000_000_000L) {
            throw new IllegalArgumentException("Replay requires positive Unix seconds");
        }
        Map<String, Long> times = new HashMap<>();
        try (Reader reader = Files.newBufferedReader(items)) {
            for (CSVRecord row : CSVFormat.DEFAULT.withFirstRecordAsHeader().withTrim().parse(reader)) {
                long time = Long.parseLong(row.get("pub_time"));
                if (time < 0 || time >= epoch) {
                    throw new IllegalArgumentException("Invalid publication time for " + row.get("id"));
                }
                times.put(row.get("id"), time);
            }
        }
        return times;
    }

    @Override
    public void execute(InitContext context) {
        ElasticsearchClient esClient = context.elasticsearch();
        String csvPath = context.model(relativePath).toString();
        String version = LocalDate.now(ZoneOffset.UTC).format(DateTimeFormatter.BASIC_ISO_DATE);
        String indexName = bootstrapRecallIndexName(kind, version) + System.currentTimeMillis();
        String aliasName = String.format("openrec-recall-%s-active", kind);
        try (StagedIndexes staged = new StagedIndexes(esClient);
             Reader reader = Files.newBufferedReader(Paths.get(csvPath))) {
            String replay = System.getenv("OPENREC_REPLAY_EPOCH_SECONDS");
            Map<String, Long> published = "new".equals(kind) && replay != null && !replay.isBlank()
                    ? replayPublicationTimes(context.data("item.csv"), Long.parseLong(replay.trim())) : null;
            staged.create(indexName, RECALL_INDEX);
            long total = 0;
            long now = System.currentTimeMillis() / 1000;
            Iterable<CSVRecord> records = CSVFormat.DEFAULT.withFirstRecordAsHeader()
                    .withIgnoreEmptyLines(true).withTrim().parse(reader);
            BulkRequest.Builder bulk = new BulkRequest.Builder();
            int batchCount = 0;
            for (CSVRecord record : records) {
                Map<String, Object> document = new HashMap<>();
                document.put("scene", record.get("scene"));
                document.put("score", Double.valueOf(record.get("score")));
                if (kind.endsWith("i2i")) {
                    document.put("left_item", record.get("left_item"));
                    document.put("right_item", record.get("right_item"));
                } else if (kind.endsWith("u2u")) {
                    document.put("left_user", record.get("left_user"));
                    document.put("right_user", record.get("right_user"));
                } else if ("user-cf-u2i".equals(kind)) {
                    document.put("user", record.get("user"));
                    document.put("item", record.get("item"));
                } else {
                    document.put("item", record.get("item"));
                    if ("new".equals(kind)) {
                        document.put("publish_time", published == null
                                ? (long) (Double.parseDouble(record.get("score")) * now)
                                : Objects.requireNonNull(published.get(record.get("item")), "Missing replay item"));
                    }
                }
                String id = kind.endsWith("i2i")
                        ? record.get("scene") + ":" + record.get("left_item") + ":" + record.get("right_item")
                        : kind.endsWith("u2u")
                        ? record.get("scene") + ":" + record.get("left_user") + ":" + record.get("right_user")
                        : "user-cf-u2i".equals(kind)
                        ? record.get("scene") + ":" + record.get("user") + ":" + record.get("item")
                        : record.get("scene") + ":" + record.get("item");
                bulk.operations(op -> op.index(idx -> idx.index(indexName).id(id).document(document)));
                total++;
                batchCount++;
                if (batchCount == 1000) {
                    if (esClient.bulk(bulk.build()).errors()) {
                        throw new IllegalStateException(indexName + " bulk load failed");
                    }
                    bulk = new BulkRequest.Builder();
                    batchCount = 0;
                }
            }
            if (batchCount > 0 && esClient.bulk(bulk.build()).errors()) {
                throw new IllegalStateException(indexName + " bulk load failed");
            }
            staged.validate(aliasName, indexName, total);
            staged.activate();
        } catch (IOException e) {
            throw new RuntimeException(e);
        }
        log.info("init {} recall data finished: {} -> {}", kind, indexName, aliasName);
    }
    public static String bootstrapRecallIndexName(String kind, String version) {
        // Reserve r000 for fixture imports; the scheduled publisher starts at r001.
        return String.format("openrec-recall-%s-%s-r000", kind, version);
    }
}
