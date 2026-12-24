"""Сравнение времени выдачи PriceLens до и после оптимизации trade-запросов.

Скрипт эмулирует ответы trade2 с заданной задержкой сети и измеряет:
- legacy: последовательный fetch пачек, результат показывается только в конце;
- new: параллельный fetch пачек и прогрессивная выдача (on_chunk).

Запуск: python tools/bench_trade_timing.py
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pricelens import trade_client as tc

IDS = [str(index) for index in range(1, 21)]


class _Response:
    def __init__(self, payload):
        self.status_code = 200
        self._payload = payload
        self.headers = {}

    def json(self):
        return self._payload


class LatencySession:
    def __init__(self, latency: float, searches_until_hit: int = 1):
        self.latency = latency
        self.searches_until_hit = max(1, int(searches_until_hit))
        self.posts = 0

    def post(self, url, **kwargs):
        self.posts += 1
        time.sleep(self.latency)
        if self.posts < self.searches_until_hit:
            return _Response({"id": f"q{self.posts}", "total": 0, "result": []})
        return _Response({"id": f"q{self.posts}", "total": 20, "result": IDS})

    def get(self, url, **kwargs):
        time.sleep(self.latency)
        ids = url.rsplit("/", 1)[-1].split(",")
        return _Response(
            {
                "result": [
                    {"id": item_id, "listing": {"price": {"amount": 10, "currency": "chaos"}}}
                    for item_id in ids
                ]
            }
        )


def _search_until_hit(client, max_attempts: int = 3):
    for _attempt in range(max_attempts):
        found = client.search({"status": {"option": "online"}})
        if not found:
            return None
        try:
            total = int(found.get("total") or 0)
        except (TypeError, ValueError):
            total = 0
        if total > 0:
            return found
    return None


def measure_legacy(latency: float, searches_until_hit: int):
    session = LatencySession(latency, searches_until_hit)
    client = tc.TradeClient(session=session, league="Standard", limiter=tc.RateLimiter(min_interval=0.5))
    start = time.perf_counter()
    found = _search_until_hit(client)
    if not found:
        return None
    search_done = time.perf_counter() - start
    ids = [entry for entry in found.get("result") or [] if isinstance(entry, str)]
    client.fetch(ids[:15], str(found.get("id") or ""))
    finished = time.perf_counter() - start
    # Старый интерфейс не показывал прогресс: первая обратная связь = финал.
    return {
        "search_done": search_done,
        "first_feedback": finished,
        "first_listings": finished,
        "finished": finished,
    }


def measure_new(latency: float, searches_until_hit: int):
    session = LatencySession(latency, searches_until_hit)
    client = tc.TradeClient(session=session, league="Standard", limiter=tc.RateLimiter(min_interval=0.5))
    start = time.perf_counter()
    found = _search_until_hit(client)
    if not found:
        return None
    search_done = time.perf_counter() - start
    ids = [entry for entry in found.get("result") or [] if isinstance(entry, str)]
    first_chunk = {"at": None}

    def on_chunk(_index, _rows, _count):
        if first_chunk["at"] is None:
            first_chunk["at"] = time.perf_counter() - start

    client.fetch(ids[:20], str(found.get("id") or ""), concurrent=True, on_chunk=on_chunk)
    finished = time.perf_counter() - start
    return {
        "search_done": search_done,
        "first_feedback": search_done,
        "first_listings": first_chunk["at"] if first_chunk["at"] is not None else finished,
        "finished": finished,
    }


def main() -> int:
    print("Эмуляция задержки сети; время в секундах, первый показ = первая обратная связь в UI.")
    print()
    for searches_until_hit, label in ((1, "1 поиск (обычный сценарий)"), (2, "2 поиска (fallback-план)")):
        print(f"### {label}")
        print("| Задержка сети | Старый: первый показ | Новый: первый показ | Старый: все лоты | Новый: все лоты | Ускорение (до всех лотов) |")
        print("|---|---:|---:|---:|---:|---:|")
        for latency in (0.1, 0.25, 0.5):
            old = measure_legacy(latency, searches_until_hit)
            new = measure_new(latency, searches_until_hit)
            if old is None or new is None:
                continue
            speedup = old["finished"] / new["finished"] if new["finished"] > 0 else 0.0
            print(
                f"| {int(latency * 1000)} мс | {old['first_feedback']:.2f} | {new['first_feedback']:.2f} | "
                f"{old['finished']:.2f} | {new['finished']:.2f} | ×{speedup:.2f} |"
            )
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
