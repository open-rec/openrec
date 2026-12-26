package com.openrec.example.task;

import co.elastic.clients.elasticsearch.ElasticsearchClient;
import co.elastic.clients.elasticsearch.indices.UpdateAliasesRequest;
import co.elastic.clients.elasticsearch.indices.add_block.IndicesBlockOptions;
import java.io.IOException;
import java.io.StringReader;
import java.util.ArrayList;
import java.util.List;

/** One bootstrap import. Only indexes created by this import may be discarded. */
final class StagedIndexes implements AutoCloseable {
    private final ElasticsearchClient client;
    private final List<String> created = new ArrayList<>();
    private final UpdateAliasesRequest.Builder changes = new UpdateAliasesRequest.Builder();
    private int validated;
    private boolean submitted;

    StagedIndexes(ElasticsearchClient client) {
        this.client = client;
    }

    void create(String name, String mapping) throws IOException {
        if (!client.indices().create(i -> i.index(name).withJson(new StringReader(mapping))).acknowledged()) {
            throw new IllegalStateException(name + " create failed");
        }
        created.add(name);
    }

    void validate(String alias, String name, long expected) throws IOException {
        if (expected <= 0 || !created.contains(name)) {
            throw new IllegalStateException(name + " empty or unknown staging index");
        }
        if (!client.indices().addBlock(b -> b.index(name).block(IndicesBlockOptions.Write)).acknowledged()) {
            throw new IllegalStateException(name + " write block failed");
        }
        client.indices().refresh(i -> i.index(name));
        if (client.count(c -> c.index(name)).count() != expected) {
            throw new IllegalStateException(name + " document count mismatch");
        }
        if (client.indices().existsAlias(a -> a.name(alias)).value()) {
            for (String old : client.indices().getAlias(a -> a.name(alias)).result().keySet()) {
                changes.actions(a -> a.remove(r -> r.index(old).alias(alias).mustExist(true)));
            }
        } else if (client.indices().exists(i -> i.index(alias)).value()) {
            // Migrate a legacy concrete index in the same cluster-state update.
            changes.actions(a -> a.removeIndex(r -> r.index(alias)));
        }
        changes.actions(a -> a.add(add -> add.index(name).alias(alias)));
        validated++;
    }

    void activate() throws IOException {
        if (validated == 0 || validated != created.size()) {
            throw new IllegalStateException("incomplete or empty bootstrap import");
        }
        submitted = true;
        if (!client.indices().updateAliases(changes.build()).acknowledged()) {
            throw new IllegalStateException("alias update requires verification");
        }
    }

    @Override
    public void close() throws IOException {
        // A timeout after submission may still have switched all aliases.
        if (!submitted && !created.isEmpty()) {
            client.indices().delete(d -> d.index(created));
        }
    }
}
