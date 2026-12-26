"""Supply both demo scenes before daily recall replaces the bootstrap indexes."""
import time
import uuid

from openrec_test.client import Client, business
from openrec_test.endpoints import origin


def populate(server, prefix, now):
    # Bootstrap writes directly to serving stores. A fresh Hive history has no
    # items for the scene switch tested by the browser after daily recall.
    for scene in ("scene_0", "scene_1"):
        key = f"{prefix}_{scene}"
        items = [
            {
                "id": f"{key}_{i}", "scene": scene, "title": f"Demo item {i}",
                "status": 1, "weight": 1, "category": f"category_{i % 4}",
                "tags": "item,demo,category_0", "pubTime": str(now - 300 + i),
                "modifyTime": str(now - 300 + i), "expireTime": str(now + 86400),
            }
            for i in range(48)
        ]
        # Three overlapping passes give every item clicks from distinct users.
        events = [
            {
                "userId": f"{key}_u{(i // 4) % 17}" if i else "user_0",
                "itemId": items[i % len(items)]["id"], "scene": scene,
                "traceId": f"{key}_e{i}", "deviceId": "autotest", "isLogin": True,
                "type": "click", "value": "1", "time": str(now - 180 + i),
            }
            for i in range(3 * len(items) + 1)
        ]
        for kind, rows in (("item", items), ("event", events)):
            business(server.request(f"/api/push/{kind}", {
                "requestId": f"{key}_{kind}", "body": {"cmd": "INSERT", "data": rows},
            }))
            print(f"Published {len(rows)} {kind} records for {scene} ({key})", flush=True)


if __name__ == "__main__":
    populate(Client(origin("server")), f"autotest_{uuid.uuid4().hex}", int(time.time()))
