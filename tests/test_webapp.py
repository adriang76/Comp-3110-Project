import json
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import urlopen

from src.main.webapp import WebConfig, create_server


class TestWebServerMilestone(unittest.TestCase):
    def setUp(self):
        self.server = create_server("127.0.0.1", 0, WebConfig())
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        host, port = self.server.server_address[:2]
        self.base_url = f"http://{host}:{port}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def test_loopback_server_exposes_health_endpoint(self):
        with urlopen(self.base_url + "/api/health", timeout=2) as response:
            self.assertEqual(response.status, 200)
            self.assertIn(b'"status": "ok"', response.read())
            self.assertEqual(response.headers.get("X-Content-Type-Options"), "nosniff")

    def test_static_mapping_ui_assets_are_served_with_expected_content_types(self):
        for path, content_type in (
            ("/", "text/html"),
            ("/app.js", "text/javascript"),
            ("/style.css", "text/css"),
        ):
            with self.subTest(path=path), urlopen(self.base_url + path, timeout=2) as response:
                body = response.read()
                self.assertEqual(response.status, 200)
                self.assertIn(content_type, response.headers.get("Content-Type", ""))
                self.assertTrue(body)

    def test_ui_page_contains_mapping_visualization_hooks(self):
        with urlopen(self.base_url + "/", timeout=2) as response:
            page = response.read().decode("utf-8")
        self.assertIn('id="old-lines"', page)
        self.assertIn('id="new-lines"', page)
        self.assertIn('id="connections"', page)
        self.assertIn('id="strategy"', page)

    def test_judge_inspector_asset_is_served(self):
        with urlopen(self.base_url + "/app.js", timeout=2) as response:
            script = response.read().decode("utf-8")
        self.assertIn("function renderInspector()", script)
        self.assertIn("vote.reliability", script)
        self.assertIn("vote.weight", script)

    def test_dataset_endpoint_exposes_existing_repository_examples(self):
        with urlopen(self.base_url + "/api/datasets", timeout=2) as response:
            payload = json.loads(response.read())
        self.assertEqual(
            set(payload["datasets"]),
            {"calculator", "counter", "ValidAnagram", "mincostclimbingstairs", "perfectsquares"},
        )

    def test_browser_bundle_has_demo_and_csv_controls(self):
        with urlopen(self.base_url + "/", timeout=2) as response:
            page = response.read().decode("utf-8")
        with urlopen(self.base_url + "/app.js", timeout=2) as response:
            script = response.read().decode("utf-8")
        self.assertIn('id="sample"', page)
        self.assertIn('id="csv"', page)
        self.assertIn("/api/datasets", script)
        self.assertIn("line-mappings.csv", script)

    def test_unknown_route_returns_json_404(self):
        with self.assertRaises(HTTPError) as error:
            urlopen(self.base_url + "/nope", timeout=2)
        self.assertEqual(error.exception.code, 404)
        self.assertIn(b"Not found", error.exception.read())

    def test_non_loopback_bind_is_refused(self):
        with self.assertRaisesRegex(ValueError, "local-only"):
            create_server("0.0.0.0", 0)


if __name__ == "__main__":
    unittest.main()
