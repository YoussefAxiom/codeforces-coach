"""A small Codeforces API client: stdlib only, with a disk cache.

The public API (https://codeforces.com/apiHelp) returns JSON of the shape
{"status": "OK", "result": ...} or {"status": "FAILED", "comment": ...}.
Every call here is cached on disk for a while so repeated runs do not hammer
the API, and the cache can be bypassed for tests.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable

API_ROOT = "https://codeforces.com/api"
DEFAULT_TTL_SECONDS = 6 * 60 * 60


class CodeforcesError(RuntimeError):
    """The API answered with status FAILED, or the request did not go through."""


def _default_cache_dir() -> Path:
    override = os.environ.get("CFCOACH_CACHE")
    if override:
        return Path(override)
    return Path.home() / ".cache" / "cfcoach"


class CodeforcesClient:
    """Thin wrapper around the read-only Codeforces API endpoints."""

    def __init__(
        self,
        cache_dir: Path | str | None = None,
        ttl_seconds: int = DEFAULT_TTL_SECONDS,
        timeout: float = 20.0,
        fetch: Callable[[str, dict[str, str]], dict[str, Any]] | None = None,
        use_cache: bool = True,
    ) -> None:
        self.cache_dir = Path(cache_dir) if cache_dir else _default_cache_dir()
        self.ttl_seconds = ttl_seconds
        self.timeout = timeout
        self._fetch = fetch or self._http_fetch
        self.use_cache = use_cache
        self.network_calls = 0
        self.cache_hits = 0

    # -- transport ---------------------------------------------------------
    def _http_fetch(self, method: str, params: dict[str, str]) -> dict[str, Any]:
        query = urllib.parse.urlencode(params)
        url = f"{API_ROOT}/{method}" + (f"?{query}" if query else "")
        request = urllib.request.Request(url, headers={"User-Agent": "cfcoach/1.0"})
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                payload = response.read().decode("utf-8")
        except urllib.error.HTTPError as exc:  # 400 with a JSON body is normal
            payload = exc.read().decode("utf-8", "replace")
            if not payload:
                raise CodeforcesError(f"HTTP {exc.code} from {method}") from exc
        except urllib.error.URLError as exc:
            raise CodeforcesError(f"could not reach codeforces.com: {exc.reason}") from exc
        self.network_calls += 1
        try:
            return json.loads(payload)
        except json.JSONDecodeError as exc:
            raise CodeforcesError(f"{method} returned non-JSON output") from exc

    # -- cache -------------------------------------------------------------
    def _cache_path(self, method: str, params: dict[str, str]) -> Path:
        key = method + "?" + "&".join(f"{k}={v}" for k, v in sorted(params.items()))
        digest = hashlib.sha256(key.encode("utf-8")).hexdigest()[:24]
        return self.cache_dir / f"{method.replace('.', '_')}-{digest}.json"

    def _read_cache(self, path: Path) -> dict[str, Any] | None:
        if not self.use_cache or not path.exists():
            return None
        if time.time() - path.stat().st_mtime > self.ttl_seconds:
            return None
        try:
            with path.open(encoding="utf-8") as handle:
                return json.load(handle)
        except (OSError, json.JSONDecodeError):
            return None

    def _write_cache(self, path: Path, payload: dict[str, Any]) -> None:
        if not self.use_cache:
            return
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            with tmp.open("w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False)
            tmp.replace(path)
        except OSError:
            pass  # a cache we cannot write is not worth failing a run over

    # -- calls -------------------------------------------------------------
    def call(self, method: str, **params: Any) -> Any:
        # The API names its paging parameter "from"; Python cannot use a keyword
        # called `from`, so callers pass from_ and it is renamed here.
        params = {("from" if k == "from_" else k): str(v) for k, v in params.items() if v is not None}
        cache_path = self._cache_path(method, params)
        cached = self._read_cache(cache_path)
        if cached is not None:
            self.cache_hits += 1
            payload = cached
        else:
            payload = self._fetch(method, params)
            # A FAILED answer is a transient condition (rate limit, temporary
            # outage), not a result: caching it would hide the retry for hours.
            if payload.get("status") == "OK":
                self._write_cache(cache_path, payload)

        if payload.get("status") != "OK":
            raise CodeforcesError(payload.get("comment") or f"{method} failed")
        return payload.get("result")

    def user_info(self, handle: str) -> dict[str, Any]:
        result = self.call("user.info", handles=handle)
        if not result:
            raise CodeforcesError(f"unknown handle: {handle}")
        return result[0]

    def user_status(self, handle: str, count: int = 10000) -> list[dict[str, Any]]:
        """Submissions, newest first. The API caps a page at 10000 rows."""
        return self.call("user.status", handle=handle, from_="1", count=str(min(count, 10000)))

    def problemset_problems(self, tags: str | None = None) -> dict[str, Any]:
        return self.call("problemset.problems", tags=tags)
