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
