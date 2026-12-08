import unittest
from urllib.error import HTTPError
from unittest.mock import MagicMock, patch

from src.main.github_fetch import GitHubFileError, fetch_github_file, github_raw_url


class TestGitHubUrlValidation(unittest.TestCase):
    def test_converts_github_blob_url_to_raw(self):
        self.assertEqual(
            github_raw_url("https://github.com/acme/demo/blob/main/src/app.py#L3"),
            "https://raw.githubusercontent.com/acme/demo/main/src/app.py",
        )

    def test_accepts_direct_raw_url(self):
        self.assertEqual(
            github_raw_url("https://raw.githubusercontent.com/acme/demo/abc123/src/app.py"),
            "https://raw.githubusercontent.com/acme/demo/abc123/src/app.py",
        )

    def test_rejects_non_https_and_non_github_hosts(self):
        for url in (
            "http://github.com/acme/demo/blob/main/app.py",
            "https://evil.example/acme/demo/blob/main/app.py",
            "https://github.com.evil.example/acme/demo/blob/main/app.py",
            "https://github.com@evil.example/acme/demo/blob/main/app.py",
        ):
            with self.subTest(url=url), self.assertRaises(GitHubFileError):
                github_raw_url(url)

    def test_rejects_folder_urls_and_encoded_traversal(self):
        for url in (
            "https://github.com/acme/demo/tree/main/src",
            "https://github.com/acme/demo/blob/main/%2e%2e/secrets.py",
            "https://github.com/acme/demo/blob/main/src%2Fapp.py",
            "https://github.com/acme/demo/blob/feature%2Fbranch/src/app.py",
        ):
            with self.subTest(url=url), self.assertRaises(GitHubFileError):
                github_raw_url(url)

    def test_rejects_query_credentials_and_nonstandard_ports(self):
        for url in (
            "https://github.com/acme/demo/blob/main/app.py?raw=1",
            "https://user:password@github.com/acme/demo/blob/main/app.py",
            "https://github.com:444/acme/demo/blob/main/app.py",
        ):
            with self.subTest(url=url), self.assertRaises(GitHubFileError):
                github_raw_url(url)


class TestGitHubFetching(unittest.TestCase):
    def test_fetch_decodes_utf8_and_preserves_lines(self):
        response = MagicMock()
        response.read.return_value = b"\xef\xbb\xbfdef run():\r\n    return 3\n"
        opener = MagicMock()
        opener.open.return_value.__enter__.return_value = response
        with patch("src.main.github_fetch.build_opener", return_value=opener):
            lines = fetch_github_file("https://github.com/acme/demo/blob/main/app.py")
        self.assertEqual(lines, ["def run():", "    return 3"])
        response.read.assert_called_once_with(120_001)

    def test_rejects_oversized_binary_too_many_lines_and_long_lines(self):
        cases = (
            (b"x" * 12, {"max_bytes": 8}),
            (b"a\n" * 4, {"max_lines": 2}),
            (b"x" * 5, {"max_line_chars": 4}),
            (b"\x00", {}),
            (b"\xff", {}),
        )
        for data, limits in cases:
            with self.subTest(limits=limits):
                response = MagicMock()
                response.read.return_value = data
                opener = MagicMock()
                opener.open.return_value.__enter__.return_value = response
                with patch("src.main.github_fetch.build_opener", return_value=opener):
                    with self.assertRaises(GitHubFileError):
                        fetch_github_file("https://github.com/acme/demo/blob/main/app.py", **limits)

    def test_does_not_follow_redirects(self):
        opener = MagicMock()
        opener.open.side_effect = HTTPError(
            "https://raw.githubusercontent.com/acme/demo/main/app.py",
            302,
            "Found",
            {},
            None,
        )
        with patch("src.main.github_fetch.build_opener", return_value=opener):
            with self.assertRaisesRegex(GitHubFileError, "redirected"):
                fetch_github_file("https://github.com/acme/demo/blob/main/app.py")

    def test_network_and_http_errors_are_actionable(self):
        opener = MagicMock()
        opener.open.side_effect = HTTPError("url", 404, "Not Found", {}, None)
        with patch("src.main.github_fetch.build_opener", return_value=opener):
            with self.assertRaisesRegex(GitHubFileError, "HTTP 404"):
                fetch_github_file("https://github.com/acme/demo/blob/main/missing.py")

        opener.open.side_effect = OSError("offline")
        with patch("src.main.github_fetch.build_opener", return_value=opener):
            with self.assertRaisesRegex(GitHubFileError, "Could not reach GitHub"):
                fetch_github_file("https://github.com/acme/demo/blob/main/app.py")


if __name__ == "__main__":
    unittest.main()
