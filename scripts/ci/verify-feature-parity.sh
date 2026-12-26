#!/usr/bin/env bash
set -Eeuo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORKSPACE="$(cd "${SCRIPT_DIR}/../../.." && pwd)"

source "${SCRIPT_DIR}/../lib/maven.sh"
source "${SCRIPT_DIR}/../lib/java.sh"
openrec_setup_java

python3 "${WORKSPACE}/openrec/model/feature/catalog/publish_catalog.py" --check

(
  cd "${WORKSPACE}/rec-algorithm"
  PYTHONPATH="${WORKSPACE}/rec-algorithm" python3 -m pytest -q \
    test/algorithm/feature/test_event_feature.py
)
(
  cd "${WORKSPACE}/data-processor"
  run_maven -pl flink,spark -am test \
    -Dtest=EventFeatureAccumulatorTest,FlinkFeatureParityTest,FlinkFeatureOperatorStateTest,SparkFeatureParityTest,SparkFeatureMicroBatchTest \
    -Dsurefire.failIfNoSpecifiedTests=false
)

echo "Python, Flink, and Spark feature parity gate passed"
