from __future__ import annotations

import re
import threading
import time
from urllib.parse import quote

import requests

from pricelens.ninja_client import USER_AGENT

SEARCH_URL = "https://www.pathofexile.com/api/trade2/search/poe2/{league}"
FETCH_URL = "https://www.pathofexile.com/api/trade2/fetch/{ids}"
SITE_URL = "https://www.pathofexile.com/trade2/search/poe2/{league}/{search_id}"
_RATE_WAIT_RE = re.compile(r"(?:wait|подождите)\D{0,20}(\d+)\s*(?:seconds?|сек)", re.IGNORECASE)


def rate_limit_seconds(error: str) -> int:
    value = str(error or "")
    if value.startswith("rate_limited:"):
        try:
            return max(0, int(value.split(":", 1)[1]))
        except (TypeError, ValueError):
            return 0
    return 0


def format_rate_limit_wait(seconds: int, language: str = "ru") -> str:
    seconds = max(0, int(seconds or 0))
    minutes, secs = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    if str(language or "").lower().startswith("en"):
        parts = []
        if hours:
            parts.append(f"{hours}h")
        if minutes:
            parts.append(f"{minutes}m")
        if secs or not parts:
            parts.append(f"{secs}s")
        return " ".join(parts)
    parts = []
    if hours:
        parts.append(f"{hours} ч")
    if minutes:
        parts.append(f"{minutes} мин")
    if secs or not parts:
        parts.append(f"{secs} с")
    return " ".join(parts)


def _response_rate_seconds(response, headers: dict) -> int:
    retry = headers.get("Retry-After")
    if retry:
        try:
            value = float(retry)
            if value > 0:
                return int(round(value))
        except (TypeError, ValueError):
            pass
    try:
        payload = response.json()
    except Exception:
        payload = None
    message = ""
    if isinstance(payload, dict):
        error = payload.get("error")
        if isinstance(error, dict):
            message = str(error.get("message") or "")
        elif isinstance(error, str):
            message = error
    match = _RATE_WAIT_RE.search(message)
    if match:
        try:
            return int(match.group(1))
        except (TypeError, ValueError):
            pass
    return 0


def search_url(league: str, search_id: str) -> str:
    if not league or not search_id:
        return ""
    return SITE_URL.format(league=quote(str(league), safe=""), search_id=quote(str(search_id), safe=""))


class RateLimiter:
    """Очередь запросов с учётом min_interval, Retry-After и X-Rate-Limit-* заголовков."""

    def __init__(self, min_interval: float = 0.5, sleep=time.sleep, clock=time.time) -> None:
        self.min_interval = max(0.0, float(min_interval))
        self._sleep = sleep
        self._clock = clock
        self._lock = threading.Lock()
        self._last: float | None = None
        self._blocked_until = 0.0
        self._times: list[float] = []
        self._rules: list[tuple[int, float, float]] = []

    def update(self, headers) -> None:
        if not headers:
            return
        get = headers.get
        now = self._clock()
        retry_after = get("Retry-After")
        if retry_after:
            try:
                delay = float(retry_after)
                with self._lock:
                    self._blocked_until = max(self._blocked_until, now + min(max(delay, 0.0), 120.0))
            except (TypeError, ValueError):
                pass
        rule_names = str(get("X-Rate-Limit-Rules") or "")
        rules: list[tuple[int, float, float]] = []
        for raw_name in rule_names.split(","):
            name = raw_name.strip()
            if not name:
                continue
            policy = str(get(f"X-Rate-Limit-{name}") or "")
            for part in policy.split(","):
                bits = part.strip().split(":")
                if len(bits) != 3:
                    continue
                try:
                    max_hits = int(bits[0])
                    period = float(bits[1])
                    penalty = float(bits[2])
                except ValueError:
                    continue
                if max_hits > 0 and period > 0:
                    rules.append((max_hits, period, penalty))
            state = str(get(f"X-Rate-Limit-{name}-State") or "")
            for part in state.split(","):
                bits = part.strip().split(":")
                if len(bits) != 3:
                    continue
                try:
                    timeout = float(bits[2])
                except ValueError:
                    continue
                if timeout > 0:
                    with self._lock:
                        self._blocked_until = max(self._blocked_until, now + min(timeout, 120.0))
        if rules:
            with self._lock:
                self._rules = rules

    def wait(self) -> None:
        while True:
            with self._lock:
                now = self._clock()
                wait_until = self._blocked_until
                if self._last is not None:
                    wait_until = max(wait_until, self._last + self.min_interval)
                for max_hits, period, _penalty in self._rules:
                    recent = [t for t in self._times if now - t < period]
                    if len(recent) >= max_hits:
                        wait_until = max(wait_until, min(recent) + period)
                delay = wait_until - now
                if delay <= 0:
                    self._times = [t for t in self._times if now - t < 300.0] + [now]
                    self._last = now
                    return
            self._sleep(min(delay, 30.0))


class TradeClient:
    def __init__(
        self,
        session=None,
        league: str = "",
        poesessid: str = "",
        limiter: RateLimiter | None = None,
        timeout: int = 15,
        sleep=time.sleep,
        clock=time.time,
    ) -> None:
        self.session = session or requests.Session()
        self.league = league or ""
        self.poesessid = str(poesessid or "").strip()
        self.limiter = limiter or RateLimiter(sleep=sleep, clock=clock)
        self.timeout = timeout
        self._sleep = sleep
        self.last_error = ""

    def _headers(self, json_body: bool = False) -> dict:
        headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
        if json_body:
            headers["Content-Type"] = "application/json"
        if self.poesessid:
            headers["Cookie"] = f"POESESSID={self.poesessid}"
        return headers

    def _call(self, method: str, url: str, **kwargs):
        for attempt in range(3):
            self.limiter.wait()
            try:
                if method == "POST":
                    response = self.session.post(url, headers=self._headers(True), timeout=self.timeout, **kwargs)
                else:
                    response = self.session.get(url, headers=self._headers(False), timeout=self.timeout, **kwargs)
            except requests.RequestException:
                self.last_error = "network"
                return None
            status = int(getattr(response, "status_code", 0) or 0)
            if status == 429:
                headers = getattr(response, "headers", None) or {}
                retry = str(headers.get("Retry-After") or "5")
                try:
                    delay = float(retry)
                except (TypeError, ValueError):
                    delay = 5.0
                if attempt < 2 and delay <= 2.0:
                    self._sleep(max(delay, 0.5))
                    continue
                seconds = _response_rate_seconds(response, headers)
                self.last_error = f"rate_limited:{seconds}" if seconds > 0 else "rate_limited"
                return None
            self.limiter.update(getattr(response, "headers", None) or {})
            if status == 200:
                try:
                    return response.json()
                except ValueError:
                    self.last_error = "invalid_json"
                    return None
            self.last_error = f"http_{status}" if status else "no_response"
            return None
        self.last_error = "rate_limited"
        return None

    def search(self, query: dict) -> dict | None:
        if not self.league or not isinstance(query, dict):
            return None
        url = SEARCH_URL.format(league=quote(self.league, safe=""))
        data = self._call("POST", url, json={"query": query, "sort": {"price": "asc"}})
        if not isinstance(data, dict) or not data.get("id"):
            return None
        return data

    def fetch(self, ids: list[str], query_id: str, chunk_size: int = 10) -> list[dict]:
        if not ids or not query_id:
            return []
        clean: list[str] = []
        for item_id in ids:
            text = str(item_id).strip()
            if text and text not in clean:
                clean.append(text)
        if not clean:
            return []
        size = max(1, int(chunk_size or 10))
        out: list[dict] = []
        for start in range(0, len(clean), size):
            chunk = clean[start:start + size]
            url = FETCH_URL.format(ids=",".join(chunk))
            data = self._call("GET", url, params={"query": query_id})
            if not isinstance(data, dict):
                break
            result = data.get("result")
            if not isinstance(result, list):
                break
            out.extend(entry for entry in result if isinstance(entry, dict))
        return out
