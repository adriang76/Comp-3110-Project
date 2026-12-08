"""Lightweight loopback-only HTTP server for the line-mapping web UI."""

from __future__ import annotations

from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import argparse
import json
from pathlib import Path
import sys
from typing import Any, Mapping
import webbrowser

from .github_fetch import GitHubFileError, fetch_github_file

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_STATIC_ROOT = REPOSITORY_ROOT / "web" / "static"
DEFAULT_DATASET_MAPPINGS = REPOSITORY_ROOT / "dataset" / "mappings"
DEFAULT_MODEL_PATH = REPOSITORY_ROOT / "models" / "reliability.joblib"
MAX_JSON_BODY = 16_000


@dataclass(frozen=True)
class WebConfig:
    """Filesystem and safety limits used by the local web server."""

    static_root: Path = DEFAULT_STATIC_ROOT
    dataset_mappings: Path = DEFAULT_DATASET_MAPPINGS
    model_path: Path = DEFAULT_MODEL_PATH


class LineMappingApplication:
    """Holds application configuration and backend operations."""

    def __init__(self, config: WebConfig | None = None) -> None:
        self.config = config or WebConfig()

    def fetch_sources(self, old_url: str, new_url: str) -> tuple[list[str], list[str]]:
        """Fetch both public GitHub files under the same resource limits."""
        return fetch_github_file(old_url), fetch_github_file(new_url)


class LineMappingHandler(BaseHTTPRequestHandler):
    """HTTP handler; route paths are allow-listed and all content is local."""

    application: LineMappingApplication
    static_routes: Mapping[str, tuple[str, str]] = {
        "/": ("index.html", "text/html; charset=utf-8"),
        "/app.js": ("app.js", "text/javascript; charset=utf-8"),
        "/style.css": ("style.css", "text/css; charset=utf-8"),
    }

    def do_GET(self) -> None:
        if self.path == "/api/health":
            self.send_json(200, {"status": "ok", "service": "line-mapping-lab"})
            return
        route = self.path.split("?", 1)[0]
        asset = self.static_routes.get(route)
        if asset is None:
            self.send_json(404, {"error": "Not found"})
            return
        file_name, content_type = asset
        asset_path = (self.application.config.static_root / file_name).resolve()
        if not asset_path.is_relative_to(self.application.config.static_root.resolve()) or not asset_path.is_file():
            self.send_json(404, {"error": "Web interface assets are not installed"})
            return
        try:
            body = asset_path.read_bytes()
        except OSError:
            self.send_json(500, {"error": "Unable to read web interface asset"})
            return
        self.send_bytes(200, body, content_type)

    def do_POST(self) -> None:
        if self.path != "/api/compare":
            self.send_json(404, {"error": "Not found"})
            return
        self.send_json(501, {"error": "Comparison API is not initialized"})

    def send_json(self, status: int, payload: Mapping[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_bytes(status, body, "application/json; charset=utf-8")

    def send_bytes(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "connect-src 'self'; img-src 'self' data:; object-src 'none'; "
            "base-uri 'none'; frame-ancestors 'none'",
        )
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format_string: str, *args: Any) -> None:
        sys.stderr.write("Line Mapping Lab: " + (format_string % args) + "\n")


def make_handler(application: LineMappingApplication):
    """Bind one application context to an HTTP handler subclass."""
    return type("ConfiguredLineMappingHandler", (LineMappingHandler,), {"application": application})


def create_server(
    host: str = "127.0.0.1",
    port: int = 8000,
    config: WebConfig | None = None,
) -> ThreadingHTTPServer:
    """Create a local HTTP server; never bind to a non-loopback default."""
    if host not in {"127.0.0.1", "localhost", "::1"}:
        raise ValueError("The demo server is local-only; bind to loopback")
    application = LineMappingApplication(config)
    return ThreadingHTTPServer((host, port), make_handler(application))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the local COMP-3110 Line Mapping Lab")
    parser.add_argument("--host", default="127.0.0.1", help="loopback host (non-loopback hosts are rejected)")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL_PATH)
    parser.add_argument("--open", action="store_true", help="open the browser after the server starts")
    args = parser.parse_args(argv)
    try:
        server = create_server(args.host, args.port, WebConfig(model_path=args.model))
    except (OSError, ValueError) as error:
        print(f"Unable to start Line Mapping Lab: {error}", file=sys.stderr)
        return 2

    address, port = server.server_address[:2]
    url = f"http://{address}:{port}"
    print(f"Line Mapping Lab: {url} (Ctrl+C to stop)", flush=True)
    if args.open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
