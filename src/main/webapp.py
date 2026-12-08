"""Lightweight loopback-only HTTP server for the line-mapping web UI."""

from __future__ import annotations

from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import argparse
import json
from pathlib import Path
import sys
from typing import Any, Mapping
from time import perf_counter
from urllib.parse import urlsplit
import webbrowser

from .adaptive_voting import adaptive_weighted_vote
from .dataset_loader import DatasetPair, load_dataset
from .ensemble import EnsembleDiffEngine
from .features import JUDGE_NAMES
from .github_fetch import GitHubFileError, fetch_github_file
from .ml_supervisor import MLReliabilitySupervisor
from .model_store import ModelCompatibilityError, load_reliability_bundle
from .movement import detect_moved_lines
from .normalize import normalize_line

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_STATIC_ROOT = REPOSITORY_ROOT / "web" / "static"
DEFAULT_DATASET_MAPPINGS = REPOSITORY_ROOT / "dataset" / "mappings"
DEFAULT_MODEL_PATH = REPOSITORY_ROOT / "models" / "reliability.joblib"
MAX_JSON_BODY = 16_000
MAX_LINES = 400
MAX_LINE_CHARS = 1_500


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
        self._model_bundle = None
        self._samples: dict[str, DatasetPair] | None = None

    def fetch_sources(self, old_url: str, new_url: str) -> tuple[list[str], list[str]]:
        """Fetch both public GitHub files under the same resource limits."""
        return fetch_github_file(old_url), fetch_github_file(new_url)

    def demo_pair(self, name: str) -> tuple[list[str], list[str]]:
        """Load a bundled pair through the repository's XML dataset loader."""
        if self._samples is None:
            self._samples = {pair.name: pair for pair in load_dataset(self.config.dataset_mappings)}
        pair = self._samples.get(name)
        if pair is None:
            raise ValueError("Unknown offline dataset example.")
        # Ground-truth annotations locate source files only; they are never
        # passed to either prediction strategy.
        return (
            pair.old_file.read_text(encoding="utf-8").splitlines(),
            pair.new_file.read_text(encoding="utf-8").splitlines(),
        )

    def compare_sources(self, old: list[str], new: list[str], strategy: str) -> dict[str, Any]:
        """Run the selected existing strategy and serialize judge diagnostics."""
        _validate_lines(old)
        _validate_lines(new)
        if strategy not in {"ml", "majority", "active"}:
            raise ValueError("Choose ML adaptive, strict majority, or equal active votes.")
        normalized_old = [normalize_line(line) for line in old]
        normalized_new = [normalize_line(line) for line in new]
        started = perf_counter()

        if strategy == "ml":
            report = MLReliabilitySupervisor(self._get_model_bundle(), use_movement=True).analyze(
                normalized_old,
                normalized_new,
            )
            predictions = report.judge_predictions
            reliabilities = report.judge_reliabilities
            voting = report.voting
            accepted = voting.mapping
            decision_records = voting.decisions
        else:
            report = EnsembleDiffEngine(movement_detector=detect_moved_lines).analyze(
                normalized_old,
                normalized_new,
            )
            predictions = report.judge_predictions
            reliabilities = None
            if strategy == "majority":
                accepted = report.voting.mapping
                decision_records = report.voting.records
            else:
                equal_weights = {
                    name: {old_line: 1.0 for old_line in mappings}
                    for name, mappings in predictions.items()
                }
                voting = adaptive_weighted_vote(
                    predictions,
                    equal_weights,
                    len(old),
                    threshold_share=0.5,
                    minimum_candidate_weight=0.0,
                )
                accepted = voting.mapping
                decision_records = voting.decisions

        elapsed_ms = round((perf_counter() - started) * 1000, 1)
        mapping_rows = []
        for old_line in range(1, len(old) + 1):
            new_line = accepted.get(old_line, -1)
            if new_line < 1:
                status = "unresolved"
                share = None
            else:
                exact = normalized_old[old_line - 1] == normalized_new[new_line - 1]
                status = "same" if exact and old_line == new_line else "shifted" if exact else "modified"
                record = decision_records[old_line]
                if strategy == "majority":
                    share = record.candidate_counts.get(new_line, 0) / max(1, record.total_judges)
                else:
                    share = record.candidate_shares.get(new_line)

            record = decision_records[old_line]
            if strategy == "majority":
                candidate_weights = dict(record.candidate_counts)
                candidate_shares = {
                    candidate: count / max(1, record.total_judges)
                    for candidate, count in candidate_weights.items()
                }
                judge_predictions = record.judge_predictions
                normalized_weights = {
                    name: (1.0 / record.total_judges if candidate is not None else 0.0)
                    for name, candidate in judge_predictions.items()
                }
            else:
                candidate_weights = record.candidate_weights
                candidate_shares = record.candidate_shares
                judge_predictions = record.judge_predictions
                normalized_weights = record.normalized_judge_weights

            votes = []
            for judge_name in JUDGE_NAMES:
                reliability = (
                    reliabilities[judge_name].get(old_line)
                    if strategy == "ml"
                    else None
                )
                votes.append({
                    "judge": judge_name,
                    "line": judge_predictions.get(judge_name),
                    "reliability": reliability,
                    "weight": normalized_weights.get(judge_name, 0.0),
                })
            candidates = [
                {"line": candidate, "weight": weight, "share": candidate_shares.get(candidate, 0.0)}
                for candidate, weight in sorted(candidate_weights.items())
            ]
            mapping_rows.append({
                "old": old_line,
                "new": new_line,
                "status": status,
                "share": share,
                "votes": votes,
                "candidates": candidates,
            })

        unresolved = sum(row["new"] < 1 for row in mapping_rows)
        coverage = len(accepted) / len(old) if old else 1.0
        return {
            "old": old,
            "new": new,
            "mappings": mapping_rows,
            "strategy": strategy,
            "elapsed_ms": elapsed_ms,
            "mapping_coverage": coverage,
            "unresolved_count": unresolved,
            "old_line_count": len(old),
            "new_line_count": len(new),
        }

    def _get_model_bundle(self):
        if self._model_bundle is None:
            try:
                self._model_bundle = load_reliability_bundle(self.config.model_path, trusted=True)
            except FileNotFoundError as error:
                raise RuntimeError(
                    f"ML model is missing at {self.config.model_path}. "
                    "Train it with python -m src.main.train_reliability."
                ) from error
            except ModelCompatibilityError as error:
                raise RuntimeError(f"ML model is incompatible: {error}") from error
        return self._model_bundle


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
        if route == "/api/datasets":
            try:
                names = sorted(pair.name for pair in load_dataset(self.application.config.dataset_mappings))
            except (OSError, ValueError) as error:
                self.send_json(500, {"error": f"Unable to load bundled demonstrations: {error}"})
                return
            self.send_json(200, {"datasets": names})
            return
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
        origin = self.headers.get("Origin")
        host = self.headers.get("Host")
        if origin is not None:
            parsed_origin = urlsplit(origin)
            if parsed_origin.scheme != "http" or parsed_origin.netloc != host:
                self.send_json(403, {"error": "Cross-origin requests are not allowed."})
                return
        content_type = self.headers.get_content_type()
        if content_type != "application/json":
            self.send_json(415, {"error": "Send comparison requests as application/json."})
            return
        try:
            content_length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self.send_json(400, {"error": "Invalid request length."})
            return
        if not 0 < content_length <= MAX_JSON_BODY:
            self.send_json(413 if content_length > MAX_JSON_BODY else 400, {"error": "Invalid request size."})
            return

        try:
            payload = json.loads(self.rfile.read(content_length).decode("utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("Request body must be a JSON object.")
            strategy = payload.get("strategy", "ml")
            if "sample" in payload:
                sample_name = payload["sample"]
                if not isinstance(sample_name, str):
                    raise ValueError("Sample name must be text.")
                old, new = self.application.demo_pair(sample_name)
            else:
                old_url, new_url = payload.get("old_url"), payload.get("new_url")
                if not isinstance(old_url, str) or not isinstance(new_url, str):
                    raise ValueError("Provide both original and modified GitHub file URLs.")
                old, new = self.application.fetch_sources(old_url, new_url)
            result = self.application.compare_sources(old, new, strategy)
            self.send_json(200, result)
        except (GitHubFileError, ValueError, UnicodeDecodeError, json.JSONDecodeError) as error:
            self.send_json(400, {"error": str(error)})
        except RuntimeError as error:
            self.send_json(503, {"error": str(error)})
        except Exception as error:
            self.log_error("comparison failed: %r", error)
            self.send_json(500, {"error": "Comparison failed. Check the server terminal."})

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


def _validate_lines(lines: list[str]) -> None:
    if not isinstance(lines, list) or any(not isinstance(line, str) for line in lines):
        raise ValueError("Source contents must be arrays of text lines.")
    if len(lines) > MAX_LINES:
        raise ValueError(f"Prototype limit: {MAX_LINES} lines per file.")
    if any("\x00" in line for line in lines):
        raise ValueError("Binary files are not supported.")
    if any(len(line) > MAX_LINE_CHARS for line in lines):
        raise ValueError(f"Prototype limit: {MAX_LINE_CHARS:,} characters per line.")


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
