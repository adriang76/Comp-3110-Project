"""Safe, size-bounded retrieval of public GitHub source files."""

from __future__ import annotations

from urllib.error import HTTPError, URLError
from urllib.parse import quote, unquote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
import re

MAX_BYTES = 120_000
MAX_LINES = 400
MAX_LINE_CHARS = 1_500
_ALLOWED_HOSTS = {"github.com", "raw.githubusercontent.com"}
_COMPONENT = re.compile(r"^[A-Za-z0-9_.-]+$")


class GitHubFileError(ValueError):
    """Invalid URL, unsafe response, or failed public GitHub request."""


class _NoRedirect(HTTPRedirectHandler):
    """Do not follow redirects to an unvalidated host."""

    def redirect_request(self, request, response, code, message, headers, new_url):
        return None


def github_raw_url(url: str) -> str:
    """Validate supported GitHub file URLs and produce a raw-content URL.

    Accepted forms are ``github.com/owner/repo/blob/ref/path`` and
    ``raw.githubusercontent.com/owner/repo/ref/path``. Refs containing slashes
    are intentionally rejected by this prototype; use a commit SHA or a single
    segment ref to avoid ambiguous URL path parsing.
    """
    if not isinstance(url, str) or not url.strip():
        raise GitHubFileError("Enter a public GitHub source-file URL.")
    try:
        parsed = urlsplit(url.strip())
        port = parsed.port
    except ValueError as error:
        raise GitHubFileError("Invalid GitHub URL.") from error
    host = (parsed.hostname or "").lower()
    if parsed.scheme.lower() != "https" or host not in _ALLOWED_HOSTS:
        raise GitHubFileError(
            "Use an HTTPS github.com blob URL or raw.githubusercontent.com file URL."
        )
    if parsed.username is not None or parsed.password is not None or (port not in (None, 443)):
        raise GitHubFileError("Credentials and non-HTTPS ports are not allowed in GitHub URLs.")
    if parsed.query:
        raise GitHubFileError("Remove URL query parameters; provide a direct file URL.")

    raw_parts = parsed.path.strip("/").split("/")
    parts = [_decode_component(part) for part in raw_parts]
    if host == "github.com":
        if len(parts) < 5 or parts[2] != "blob":
            raise GitHubFileError("Use a GitHub file link in the form /owner/repo/blob/ref/path.")
        owner, repository, _, revision = parts[:4]
        file_parts = parts[4:]
    else:
        if len(parts) < 4:
            raise GitHubFileError("Use a raw file link in the form /owner/repo/ref/path.")
        owner, repository, revision = parts[:3]
        file_parts = parts[3:]

    if not _COMPONENT.fullmatch(owner) or not _COMPONENT.fullmatch(repository):
        raise GitHubFileError("Invalid GitHub owner or repository name.")
    if not _COMPONENT.fullmatch(revision):
        raise GitHubFileError("Use a commit SHA or a ref without slashes in this prototype.")
    if not file_parts:
        raise GitHubFileError("The URL must point to a source file, not a folder.")
    encoded = "/".join(quote(part, safe="") for part in (owner, repository, revision, *file_parts))
    return f"https://raw.githubusercontent.com/{encoded}"


def fetch_github_file(
    url: str,
    timeout_seconds: float = 12.0,
    max_bytes: int = MAX_BYTES,
    max_lines: int = MAX_LINES,
    max_line_chars: int = MAX_LINE_CHARS,
) -> list[str]:
    """Fetch one public UTF-8 file with no redirects and strict resource caps."""
    raw_url = github_raw_url(url)
    request = Request(
        raw_url,
        headers={
            "User-Agent": "COMP-3110-Line-Mapping-Lab/1.0",
            "Accept": "text/plain, */*",
        },
    )
    try:
        opener = build_opener(_NoRedirect())
        with opener.open(request, timeout=timeout_seconds) as response:
            data = response.read(max_bytes + 1)
    except HTTPError as error:
        if 300 <= error.code < 400:
            raise GitHubFileError("GitHub redirected this URL; redirects are disabled for safety. Use a direct file URL.") from error
        raise GitHubFileError(
            f"GitHub returned HTTP {error.code}. Check that the file is public and the revision/path exists."
        ) from error
    except (URLError, TimeoutError, OSError) as error:
        raise GitHubFileError("Could not reach GitHub. Check the URL and network connection.") from error

    if len(data) > max_bytes:
        raise GitHubFileError(f"File exceeds the {max_bytes:,}-byte limit.")
    if b"\x00" in data:
        raise GitHubFileError("Binary files are not supported.")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise GitHubFileError("Only UTF-8 text files are supported.") from error
    lines = text.splitlines()
    if len(lines) > max_lines:
        raise GitHubFileError(f"File exceeds the {max_lines}-line limit.")
    if any(len(line) > max_line_chars for line in lines):
        raise GitHubFileError(f"A source line exceeds the {max_line_chars:,}-character limit.")
    return lines


def _decode_component(component: str) -> str:
    try:
        decoded = unquote(component, errors="strict")
    except (UnicodeDecodeError, ValueError) as error:
        raise GitHubFileError("URL contains invalid encoded path data.") from error
    if (
        not decoded
        or decoded in {".", ".."}
        or "/" in decoded
        or "\\" in decoded
        or any(ord(char) < 32 or ord(char) == 127 for char in decoded)
    ):
        raise GitHubFileError("Invalid GitHub file path component.")
    return decoded
