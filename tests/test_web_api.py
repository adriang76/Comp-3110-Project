import json
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from unittest.mock import patch

from src.main.webapp import LineMappingApplication, WebConfig, create_server


ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / "models" / "reliability.joblib"


class TestWebComparisonApplication(unittest.TestCase):
    def setUp(self):
        self.app = LineMappingApplication(WebConfig(model_path=MODEL))

    def test_existing_strategies_return_one_based_mapping_and_all_judges(self):
        old = ["alpha();", "beta();", "gamma();"]
        new = ["gamma();", "alpha();", "beta();"]
        for strategy in ("majority", "active", "ml"):
            with self.subTest(strategy=strategy):
                result = self.app.compare_sources(old, new, strategy)
                self.assertEqual(len(result["mappings"]), len(old))
                self.assertEqual([row["old"] for row in result["mappings"]], [1, 2, 3])
                self.assertTrue(all(len(row["votes"]) == 8 for row in result["mappings"]))
                mapped = [row["new"] for row in result["mappings"] if row["new"] > 0]
                self.assertEqual(len(mapped), len(set(mapped)))
                self.assertGreaterEqual(result["elapsed_ms"], 0)
                self.assertEqual(result["unresolved_count"], sum(row["new"] == -1 for row in result["mappings"]))
                self.assertAlmostEqual(result["mapping_coverage"], len(mapped) / len(old))

    def test_ml_includes_line_local_reliability_and_weight_details(self):
        old = (ROOT / "dataset" / "original" / "calculator_v1.java").read_text(encoding="utf-8").splitlines()
        new = (ROOT / "dataset" / "modified" / "calculator_v2.java").read_text(encoding="utf-8").splitlines()
        result = self.app.compare_sources(old, new, "ml")
        line_one = result["mappings"][1]
        line_two = result["mappings"][11]
        self.assertIsNotNone(line_one["votes"][0]["reliability"])
        self.assertIsNotNone(line_two["votes"][0]["reliability"])
        self.assertNotEqual(line_one["votes"][0]["reliability"], line_two["votes"][0]["reliability"])
        self.assertTrue(all(0 <= vote["weight"] <= 1 for vote in line_one["votes"]))
        self.assertTrue(line_one["candidates"])

    def test_unmatched_old_lines_are_unresolved_not_confirmed_deletions(self):
        result = self.app.compare_sources(["removed();"], [], "majority")
        self.assertEqual(result["mappings"][0]["new"], -1)
        self.assertEqual(result["mappings"][0]["status"], "unresolved")
        self.assertEqual(result["unresolved_count"], 1)

    def test_offline_demo_uses_existing_dataset_files(self):
        old, new = self.app.demo_pair("calculator")
        self.assertEqual(len(old), 14)
        self.assertEqual(len(new), 17)
        result = self.app.compare_sources(old, new, "majority")
        self.assertEqual(len(result["mappings"]), 14)

    def test_invalid_strategy_and_resource_limits_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "Choose ML adaptive"):
            self.app.compare_sources(["a"], ["a"], "unknown")
        with self.assertRaisesRegex(ValueError, "400 lines"):
            self.app.compare_sources(["a"] * 401, [], "majority")


class TestWebComparisonAPI(unittest.TestCase):
    def setUp(self):
        self.server = create_server("127.0.0.1", 0, WebConfig(model_path=MODEL))
        self.application = self.server.RequestHandlerClass.application
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        host, port = self.server.server_address[:2]
        self.base_url = f"http://{host}:{port}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def post_json(self, payload, headers=None):
        request = Request(
            self.base_url + "/api/compare",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", **(headers or {})},
            method="POST",
        )
        return urlopen(request, timeout=5)

    def test_post_api_runs_offline_dataset_demo(self):
        with self.post_json({"sample": "calculator", "strategy": "majority"}) as response:
            payload = json.loads(response.read())
        self.assertEqual(payload["strategy"], "majority")
        self.assertEqual(len(payload["mappings"]), 14)
        self.assertEqual(payload["old_line_count"], 14)

    def test_post_api_fetches_both_validated_urls(self):
        with patch.object(self.application, "fetch_sources", return_value=(
            ["old line"], ["new line"],
        )) as fetch:
            with self.post_json({
                "old_url": "https://github.com/acme/demo/blob/main/old.py",
                "new_url": "https://github.com/acme/demo/blob/main/new.py",
                "strategy": "majority",
            }) as response:
                payload = json.loads(response.read())
        fetch.assert_called_once()
        self.assertEqual(payload["old"], ["old line"])
        self.assertEqual(payload["new"], ["new line"])

    def test_invalid_origin_and_payload_return_json_errors(self):
        with self.assertRaises(HTTPError) as error:
            self.post_json({"sample": "calculator"}, {"Origin": "https://evil.example"})
        self.assertEqual(error.exception.code, 403)
        self.assertIn(b"Cross-origin", error.exception.read())

        with self.assertRaises(HTTPError) as error:
            self.post_json({"old_url": "https://evil.example/a", "new_url": "https://github.com/a/b/blob/main/f"})
        self.assertEqual(error.exception.code, 400)
        self.assertIn(b"HTTPS", error.exception.read())

    def test_api_unknown_sample_is_a_client_error(self):
        with self.assertRaises(HTTPError) as error:
            self.post_json({"sample": "not-a-dataset", "strategy": "majority"})
        self.assertEqual(error.exception.code, 400)
        self.assertIn(b"Unknown offline dataset", error.exception.read())


if __name__ == "__main__":
    unittest.main()
