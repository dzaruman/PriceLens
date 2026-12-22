import json
from pricelens import ninja_client as nc

SAMPLE = {
    "core": {"primary": "divine", "secondary": "chaos", "rates": {"chaos": 24.42, "exalted": 301.2}},
    "lines": [
        {"id": "alch", "primaryValue": 0.0035},
        {"id": "ghost", "primaryValue": 0.1},
        {"id": "zero", "primaryValue": 0},
    ],
    "items": [
        {"id": "alch", "name": "Orb of Alchemy", "image": "https://x/alch.webp", "category": "Currency", "detailsId": "orb-of-alchemy"},
        {"id": "zero", "name": "Zero Item", "image": "https://x/zero.webp", "category": "Currency", "detailsId": "zero"},
    ],
}


def test_user_agent_identifies_app_and_contact():
    from pricelens import updater as up

    assert nc.USER_AGENT.startswith("PriceLens/")
    assert "https://github.com/dzaruman/PriceLens" in nc.USER_AGENT
    assert "https://github.com/dzaruman/PriceLens" in up.USER_AGENT


def test_parse_overview_joins_lines_with_items_and_skips_unknown():
    items, rates = nc.parse_overview(SAMPLE, "Currency")
    assert list(items) == ["alch"]
    assert items["alch"]["name_en"] == "Orb of Alchemy"
    assert items["alch"]["details_id"] == "orb-of-alchemy"
    assert items["alch"]["price_div"] == 0.0035
    assert rates == {"chaos_per_div": 24.42, "exalted_per_div": 301.2}


class FakeResponse:
    def __init__(self, status_code, payload=None, headers=None):
        self.status_code = status_code
        self._payload = payload or {}
        self.headers = headers or {}

    def json(self):
        return self._payload


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def get(self, url, params=None, headers=None, timeout=None):
        self.calls.append({"url": url, "params": params, "headers": headers})
        return self.responses.pop(0)


def test_fetch_overview_retries_once_on_429_honouring_retry_after():
    session = FakeSession([
        FakeResponse(429, headers={"Retry-After": "1"}),
        FakeResponse(200, {"ok": True}, headers={"ETag": '"abc"'}),
    ])
    delays = []
    status, etag, data = nc.fetch_overview(session, "Conquerors of Wraeclast", "Currency", sleep=delays.append)
    assert (status, etag, data) == (200, '"abc"', {"ok": True})
    assert delays == [1.0]
    assert session.calls[0]["headers"]["User-Agent"] == nc.USER_AGENT


def test_fetch_snapshot_aggregates_categories_and_saves_cache(tmp_path):
    session = FakeSession([FakeResponse(200, SAMPLE, headers={"ETag": '"e1"'})])
    snap = nc.fetch_snapshot("Conquerors of Wraeclast", tmp_path, session=session, categories=["Currency"])
    assert set(snap["items"]) == {"alch"}
    assert snap["rates"]["chaos_per_div"] == 24.42
    saved = nc.load_snapshot(tmp_path)
    assert saved["items"] == snap["items"]


def test_fetch_snapshot_reuses_category_items_on_304(tmp_path):
    nc.save_snapshot(tmp_path, {"league": "L", "fetched_at": 1.0, "rates": {"chaos_per_div": 1.0, "exalted_per_div": 2.0},
                                "items": {"alch": {"id": "alch", "name_en": "Orb of Alchemy", "category": "Currency",
                                                    "image": "https://x/alch.webp", "details_id": "orb-of-alchemy", "price_div": 0.0035}}})
    (tmp_path / "etags.json").write_text(json.dumps({"Currency": '"e1"'}), encoding="utf-8")
    session = FakeSession([FakeResponse(304)])
    snap = nc.fetch_snapshot("L", tmp_path, session=session, categories=["Currency"])
    assert set(snap["items"]) == {"alch"}
    assert session.calls[0]["headers"].get("If-None-Match") == '"e1"'
    assert snap["fetched_at"] > 1.0


def test_fetch_snapshot_returns_old_when_network_fails(tmp_path):
    old = {"league": "L", "fetched_at": 1.0, "rates": {}, "items": {"alch": {"id": "alch", "category": "Currency"}}}
    nc.save_snapshot(tmp_path, old)
    session = FakeSession([FakeResponse(0)])
    snap = nc.fetch_snapshot("L", tmp_path, session=session, categories=["Currency"])
    assert snap == old


def test_get_prices_uses_fresh_cache_without_network(tmp_path):
    nc.save_snapshot(tmp_path, {"league": "L", "fetched_at": 1000.0, "rates": {}, "items": {"alch": {"id": "alch"}}})
    def boom(*a, **k):
        raise AssertionError("network must not be called")
    snap = nc.get_prices("L", tmp_path, refresh_minutes=10, now=1000.0 + 60, fetch=boom)
    assert "alch" in snap["items"]


def test_get_prices_falls_back_to_stale_cache_on_failure(tmp_path):
    old = {"league": "L", "fetched_at": 1000.0, "rates": {}, "items": {"alch": {"id": "alch"}}}
    nc.save_snapshot(tmp_path, old)
    snap = nc.get_prices("L", tmp_path, refresh_minutes=10, now=1000.0 + 9999,
                         fetch=lambda *a, **k: (_ for _ in ()).throw(RuntimeError("down")))
    assert snap["items"] == old["items"]
