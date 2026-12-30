"""Check deployed recall naming without importing Airflow or Spark."""
import ast
import csv
import json
import runpy
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest

WORKSPACE = Path(__file__).resolve().parents[3]
DAGS = WORKSPACE / 'openrec/deploy/cluster/airflow/dags'


with patch.object(sys, "path", [str(DAGS), *sys.path]):
    from openrec_workflows import CATALOG, daily_defaults
    from openrec_workflows import daily


class RecallContractTest(unittest.TestCase):
    def test_console_matches_airflow_bundle(self):
        console = WORKSPACE / "rec-console/rec_console/resources/workflows.json"
        with patch.object(sys, "path", [str(DAGS.parent), *sys.path]):
            publish = runpy.run_path(str(DAGS.parent / "publish_catalog.py"))
            self.assertEqual(publish["console_catalog"](), json.loads(console.read_text()))
        ids = {path.stem for path in DAGS.glob("openrec_*.py")}
        self.assertEqual(ids, set(CATALOG["workflows"]))

    def test_published_override_preserves_order_and_defaults(self):
        with TemporaryDirectory() as tmp, patch.object(daily, "CONFIG_DIR", Path(tmp)):
            dag_id = "openrec_daily_recall"
            override = {"algorithms": ["text_search", "new"], "retries": 4}
            (Path(tmp) / (dag_id + ".json")).write_text(json.dumps(override))
            self.assertEqual(daily.read_config(dag_id), {**daily_defaults(dag_id), **override})
            self.assertEqual(daily.read_config("openrec_daily_user_recall"),
                             daily_defaults("openrec_daily_user_recall"))

    def test_publisher_maps_user_and_item_search_separately(self):
        for target, table in (("item", "text_search"), ("user", "user_text_search")):
            with patch.object(daily, "_request", return_value={"status": "success"}) as request:
                daily.publish_recall(target, "text_search", "2026-12-26", "r003", 5)
                body = request.call_args.kwargs["body"]
                self.assertEqual(body["output_table"], "openrec.recall_" + table)
                self.assertEqual(body.get("target_type", "item"), target)
                self.assertEqual(body["max_index_versions"], 5)

    def test_files_dags_publishers_and_graphs_agree(self):
        if not (WORKSPACE / 'rec-server').is_dir():
            self.skipTest('requires sibling source repositories')
        manifest_path = WORKSPACE / 'openrec/model/default.manifest.json'
        manifest = json.loads(manifest_path.read_text()) if manifest_path.is_file() else None
        publisher = runpy.run_path(str(WORKSPACE / 'rec-algorithm/spark/recall/catalog.py'))['SERVING_TABLES']
        tree = ast.parse((WORKSPACE / 'rec-algorithm/spark/publisher/embedding.py').read_text())
        publish = next(node for node in tree.body if isinstance(node, ast.FunctionDef)
                       and node.name == 'publish_embedding')
        defaults = dict(zip((arg.arg for arg in publish.args.args[-len(publish.args.defaults):]),
                            map(ast.literal_eval, publish.args.defaults)))
        self.assertEqual(defaults['index_suffix'], 'item-seq-emb-index')
        initializer = (WORKSPACE / 'openrec/init/src/main/java/com/openrec/example/task/SequenceEmbeddingTask.java').read_text()
        self.assertIn('"%s-item-seq-emb-index"', initializer)

        for target, dag_name in (('item', 'openrec_daily_recall.py'),
                                 ('user', 'openrec_daily_user_recall.py')):
            dag_id = Path(dag_name).stem
            definition = CATALOG["workflows"][dag_id]
            self.assertEqual(definition["target"], target)
            algorithms = {row["id"]: row for row in definition["algorithms"]}
            graph = json.loads((WORKSPACE / f'rec-server/server/src/main/resources/{target}_graph.json').read_text())
            for node in graph['nodes']:
                content = node.get('content') or {}
                if 'tableName' in content:
                    self.assertRegex(content['tableName'], r'^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$')
                if 'recallType' in content:
                    self.assertRegex(content['recallType'], r'^[a-z][a-z0-9]*(?:_[a-z0-9]+)*$')
            if target in ('item', 'user'):
                search = next(node for node in graph['nodes'] if node['name'] == f'{target}_search')
                self.assertEqual(search['clazz'], f'com.openrec.graph.node.{target}.SearchNode')
                self.assertEqual(search['configClazz'], 'com.openrec.graph.config.SearchConfig')
                self.assertEqual(search['content']['recallType'], f'{target}_search')
                self.assertEqual(search['content']['queryParam'], 'query')
                self.assertEqual(search['content']['textField'], 'text')
            channels = {node['content']['recallType']: node['content']['tableName']
                        for node in graph['nodes'] if node.get('content') and 'tableName' in node['content']}
            self.assertEqual(set(channels), {row["channel"] for row in algorithms.values()})
            for row in algorithms.values():
                self.assertEqual(row["table"], channels[row["channel"]])
            self.assertEqual(algorithms["text_search"]["table"], target + "-search")
            defaults = set(daily_defaults(dag_id)['algorithms'])
            self.assertNotIn('query_title_emb', defaults)
            self.assertEqual(defaults, set(algorithms) - {'query_title_emb'})
            for algorithm in algorithms:
                with self.subTest(target=target, algorithm=algorithm):
                    artifact = "item_title_emb" if algorithm == "query_title_emb" else algorithm
                    path = WORKSPACE / f'openrec/model/recall/{target}/{artifact}.csv'
                    if manifest is not None and (algorithm != 'query_title_emb' or
                            f'recall/{target}/{artifact}.csv' in manifest['outputs']):
                        self.assertTrue(path.is_file(), path)
                    channel = algorithms[algorithm]["channel"]
                    if algorithm == 'item_seq_emb':
                        self.assertEqual(channels[channel], 'item-seq-emb')
                        self.assertEqual(channels['query_title_emb'], 'query-title-emb')
                        self.assertNotEqual(channels['query_title_emb'], channels[channel])
                    else:
                        table = f'{target}-search' if algorithm == 'text_search' else publisher[algorithm]
                        self.assertEqual(algorithms[algorithm]["table"], table)
                        self.assertEqual(channels[channel], table)
                    if target == 'user' and path.is_file():
                        with path.open() as stream:
                            self.assertEqual(next(csv.reader(stream)),
                                             ['scene', 'user', 'text'] if algorithm == 'text_search' else
                                             ['scene', 'left_user', 'right_user', 'score'])

    def test_daily_verification_is_read_only_and_checks_sequence_aliases(self):
        for dag_id in ("openrec_daily_recall", "openrec_daily_user_recall"):
            definition = CATALOG["workflows"][dag_id]
            channels = {row["channel"] for row in definition["algorithms"]}
            probe = dict(scene="books", userId="reader", query="fiction")
            calls = []
            alias = 'books-item-seq-emb-index'
            aliases = {alias: [alias + '-20261226-r001'], 'other-item-seq-emb-index': ['bootstrap']}

            def request(url, **kwargs):
                if url.endswith('sequence-aliases'):
                    return aliases
                if '/api/recall/releases/' in url:
                    table = url.rsplit('/', 1)[-1]
                    return {'active_indexes': [f'openrec-recall-{table}-20261226-r001']}
                calls.append(kwargs['body']['body'])
                return {'code': 200, 'status': True, 'data': {'recallDiagnostics': [
                    dict(channel=c, status='SUCCESS', candidateCount=2)
                    for c in channels]}}

            algorithms = daily_defaults(dag_id)["algorithms"]
            args = (dag_id, "2026-12-26", "r001", algorithms)
            with patch.object(daily, "_request", side_effect=request):
                sequence = None
                if "item_seq_emb" in algorithms:
                    with self.assertRaisesRegex(RuntimeError, "sequence alias"):
                        daily.verify_recall(*args, {"probe": None})
                    sequence = {"sequence_aliases": [alias]}
                result = daily.verify_recall(*args, {"probe": None}, sequence)
                self.assertEqual(result["online"], "skipped")
                self.assertEqual(calls, [])
                result = daily.verify_recall(*args, {"probe": probe}, sequence)
                self.assertEqual(result["online"], "verified")
                self.assertEqual(calls[0]["userId"], "reader")
                self.assertEqual(calls[0]["scene"], "books")
                self.assertEqual(calls[0]["params"]["query"], "fiction")
                self.assertEqual("type" in calls[0], definition["target"] == "item")
                if sequence:
                    aliases[alias] = ["stale"]
                    with self.assertRaisesRegex(RuntimeError, "sequence alias"):
                        daily.verify_recall(*args, {"probe": probe}, sequence)
                    self.assertEqual(len(calls), 1)
        self.assertNotIn("_redis_command", Path(daily.__file__).read_text())
        self.assertNotIn('_redis_command("DEL"', (DAGS / 'openrec_cluster_bootstrap.py').read_text())

    def test_language_vector_tables_match_bundle_and_entity_ids(self):
        import hashlib
        import math

        root = WORKSPACE / 'openrec/model/recall/item'
        manifest_path = WORKSPACE / 'openrec/model/default.manifest.json'
        if not manifest_path.is_file():
            self.skipTest('optional precomputed model bundle is absent')
        manifest = json.loads(manifest_path.read_text())
        if 'recall/item/item_title_emb.csv' not in manifest['outputs']:
            self.skipTest('CPU bootstrap bundle has no optional language vectors')
        identities = []
        for name in ('item_title_emb.csv',):
            path = root / name
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), manifest['outputs']['recall/item/' + name])
            with path.open() as stream:
                rows = list(csv.DictReader(stream))
            identities.append([(row['scene'], row['item']) for row in rows])
            self.assertTrue(rows)
            for row in rows:
                vector = json.loads(row['vector'])
                self.assertEqual(len(vector), 1024)
                self.assertAlmostEqual(math.sqrt(sum(value * value for value in vector)), 1., places=5)
        with (WORKSPACE / 'openrec/data/test/item.csv').open() as stream:
            expected = [(row['scene'], row['id']) for row in csv.DictReader(stream)]
        self.assertEqual(identities[0], expected)
        self.assertFalse((root / 'item_content_emb.csv').exists())
        self.assertFalse((root / 'query_embedding.csv').exists())
