"""Submit rank training without replaying a job the runner may have accepted."""

import json
import logging
import time
import urllib.error
import urllib.request


RUNNER = "http://rec-algorithm-runner:8090/jobs/rank/train"


def submit_training(payload, *, attempts=25, interval=5):
    request = urllib.request.Request(
        RUNNER, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"}
    )
    for attempt in range(1, attempts + 1):
        try:
            with urllib.request.urlopen(request, timeout=7200) as response:
                return json.loads(response.read())
        except urllib.error.HTTPError as error:
            with error:
                detail = error.read().decode(errors="replace")
            try:
                rejection = json.loads(detail)
            except ValueError:
                rejection = None
            busy = (error.code == 409 and isinstance(rejection, dict)
                    and rejection.get("reason") == "runner_busy")
            if not busy or attempt == attempts:
                raise RuntimeError(f"training runner rejected request (HTTP {error.code}): {detail}") from error
            logging.info("Spark runner busy, retrying training submission in %s seconds (%s/%s)",
                         interval, attempt, attempts)
            time.sleep(interval)
