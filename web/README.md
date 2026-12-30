# OpenRec Web Demo

Explore live recommendation results, inspect retrieval and ranking scores, and send feedback
from a desktop or phone. The Spring Boot application serves the page and calls rec-server
through the Java SDK. The browser needs access only to the demo port.

The first visit follows the browser language. Use the header button to switch between English and Simplified Chinese. The browser remembers the choice for this site. A language change preserves the user, scene, feed and preview revision.

From the distribution root with [matching components](../docs/deployment.md), run

```bash
./deploy/start.sh standalone
```

Open [localhost:12345](http://localhost:12345). On a phone connected to the same trusted
development network, use the host's reachable address in place of `localhost`.

- Browse **猜你喜欢**, **热门推荐** and **新品推荐**. Open a card for **相关推荐**.
  Going back restores the previous list and scroll position.
- Choose **推荐解释** for the actual recall channels, ranking score and available routing
  information. The illustrations are generated locally from item IDs.
- Use **设置** and **行为** on a phone. On larger screens, the same controls appear above
  the list. Change the user, scene or active experiment, then inspect the next result.

[Walkthrough and feedback](docs/usage.md) · [Build and API](docs/reference.md) ·
[Online A/B experiments](../docs/online-experiments.md) · [Cluster](../deploy/cluster/)
