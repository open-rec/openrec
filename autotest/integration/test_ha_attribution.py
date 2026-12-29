"""A/A report integrity check for a disposable, fully initialized Cluster."""
import secrets
import time

import pytest

from openrec_test import ha_checks
from openrec_test.client import eventually
from openrec_test.lifecycle import cleanup_guard


@pytest.mark.cluster
def test_attribution_delivery(clients):
    console, server = clients["console"], clients["server"].base
    path = "/api/experiments"
    if console.request(path)["active"]:
        pytest.skip("requires a clean experiment catalog")
    cohort = secrets.token_hex(12)
    # Two simultaneous connections through the gateway use the normal console entry point.
    winner = ha_checks.start_experiment([console.base, console.base], cohort)
    identity = winner["ab_id"]
    try:
        def synchronized(state):
            peers = state["replicaSync"]
            return (state["synced"] and state["active"] == [identity]
                    and (peers is None or peers["matched"] == peers["total"]))

        eventually(lambda: console.request(path), synchronized, timeout=30)
        samples = ha_checks.attribution_requests(
            server, cohort, identity, [f"user_{n}" for n in range(1, 25)])
        ha_checks.send_feedback(server, samples, int(time.time()))

        def report():
            return console.request(f"{path}/{identity}/reports", method="POST", params={"revision": 1})

        def delivered(data):
            groups = data["groups"].values()
            return (sum(g["clicked"] for g in groups) >= len(samples)
                    and sum(g["invalid"] for g in groups) >= 1
                    and not any(g["missing"] for g in groups))

        ha_checks.verify_attribution(eventually(report, delivered, timeout=240, interval=5), samples)
    finally:
        with cleanup_guard():
            console.request(f"{path}/{identity}/actions", {
                "action": "stop", "key": secrets.token_hex(12), "actor": "autotest",
                "reason": "finish attribution check", "sampleUser": "user_0",
                "expectedRevision": winner["revision"], "expectedVersion": winner["version"]})
