package com.openrec.example.task;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Map;

import org.junit.Test;
import static org.junit.Assert.*;

public class ReplayPublicationTest {
    @Test
    public void usesPublicationSecondsAndRejectsTheHoldoutBoundary() throws Exception {
        Path items = Files.createTempFile("openrec-replay", ".csv");
        try {
            Files.writeString(items, "id,pub_time\na,10\nb,20\n");
            assertEquals(Map.of("a", 10L, "b", 20L), RecallTableTask.replayPublicationTimes(items, 21));
            try {
                RecallTableTask.replayPublicationTimes(items, 20);
                fail("a publication at the cutoff must not enter the replay");
            } catch (IllegalArgumentException expected) {
                assertTrue(expected.getMessage().contains("publication time"));
            }
        } finally {
            Files.deleteIfExists(items);
        }
    }
}
