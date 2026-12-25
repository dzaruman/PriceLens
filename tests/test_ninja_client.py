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


SOUL_SAMPLE = {
    "core": {"rates": {"chaos": 25.0, "exalted": 300.0}},
    "lines": [{"id": "soul-core-of-azcapa", "primaryValue": 0.5}],
    "items": [
        {
            "id": "soul-core-of-azcapa",
            "name": "Soul Core of Azcapa",
            "image": "",
            "category": "Vaal",
            "detailsId": "soul-core-of-azcapa",
        }
    ],
}


def test_parse_overview_stores_requested_category_for_soul_cores():
    items, _rates = nc.parse_overview(SOUL_SAMPLE, "SoulCores")
    assert items["soul-core-of-azcapa"]["category"] == "SoulCores"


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
    nc.save_snapshot(tmp_path, {"league": "L", "version": nc.SNAPSHOT_VERSION, "fetched_at": 1.0, "rates": {"chaos_per_div": 1.0, "exalted_per_div": 2.0},
                                "items": {"alch": {"id": "alch", "name_en": "Orb of Alchemy", "category": "Currency",
                                                    "image": "https://x/alch.webp", "details_id": "orb-of-alchemy", "price_div": 0.0035}}})
    (tmp_path / "etags.json").write_text(json.dumps({"Currency": '"e1"'}), encoding="utf-8")
    session = FakeSession([FakeResponse(304)])
    snap = nc.fetch_snapshot("L", tmp_path, session=session, categories=["Currency"])
    assert set(snap["items"]) == {"alch"}
    assert session.calls[0]["headers"].get("If-None-Match") == '"e1"'
    assert snap["fetched_at"] > 1.0
    etags = json.loads((tmp_path / "etags.json").read_text(encoding="utf-8"))
    assert etags == {"L": {"Currency": '"e1"'}}
    assert snap["version"] == nc.SNAPSHOT_VERSION


def test_fetch_snapshot_304_keeps_soul_cores_and_drops_other_categories(tmp_path):
    nc.save_snapshot(tmp_path, {
        "league": "L",
        "version": nc.SNAPSHOT_VERSION,
        "fetched_at": 1.0,
        "rates": {},
        "items": {
            "soul-core-of-azcapa": {"id": "soul-core-of-azcapa", "category": "SoulCores", "price_div": 0.5},
            "idol-of-alira": {"id": "idol-of-alira", "category": "Idols", "price_div": 1.0},
        },
    })
    (tmp_path / "etags.json").write_text(
        json.dumps({"L": {"SoulCores": '"e1"'}}), encoding="utf-8"
    )
    session = FakeSession([FakeResponse(304)])
    snap = nc.fetch_snapshot("L", tmp_path, session=session, categories=["SoulCores"])
    assert set(snap["items"]) == {"soul-core-of-azcapa"}
    assert snap["items"]["soul-core-of-azcapa"]["category"] == "SoulCores"
    assert session.calls[0]["headers"].get("If-None-Match") == '"e1"'


def test_fetch_snapshot_migrates_old_snapshot_without_reusing_etags(tmp_path):
    nc.save_snapshot(tmp_path, {
        "league": "L",
        "fetched_at": 1.0,
        "rates": {},
        "items": {"old": {"id": "old", "category": "Currency"}},
    })
    (tmp_path / "etags.json").write_text(
        json.dumps({"L": {"SoulCores": '"stale"'}}), encoding="utf-8"
    )
    session = FakeSession([FakeResponse(200, SOUL_SAMPLE, headers={"ETag": '"e2"'})])
    snap = nc.fetch_snapshot("L", tmp_path, session=session, categories=["SoulCores"])
    assert "If-None-Match" not in session.calls[0]["headers"]
    assert snap["items"]["soul-core-of-azcapa"]["category"] == "SoulCores"
    assert snap["version"] == nc.SNAPSHOT_VERSION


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


def test_fetch_leagues_parses_list_and_skips_invalid_entries():
    session = FakeSession([
        FakeResponse(200, [
            {"id": "Conquerors of Wraeclast", "name": "Conquerors of Wraeclast"},
            {"id": "Standard", "name": "Standard"},
            {"id": "Standard", "name": "Duplicate"},
            {"id": "", "name": "No id"},
            {"name": "Missing id"},
            "garbage",
        ]),
    ])
    leagues = nc.fetch_leagues(session=session)
    assert leagues == [
        {"id": "Conquerors of Wraeclast", "name": "Conquerors of Wraeclast"},
        {"id": "Standard", "name": "Standard"},
    ]
    assert session.calls[0]["headers"]["User-Agent"] == nc.USER_AGENT


def test_fetch_leagues_returns_empty_on_errors():
    assert nc.fetch_leagues(session=FakeSession([FakeResponse(500)])) == []
    assert nc.fetch_leagues(session=FakeSession([FakeResponse(200, {"not": "list"})])) == []

    class BrokenSession:
        def get(self, *args, **kwargs):
            raise nc.requests.RequestException("offline")

    assert nc.fetch_leagues(session=BrokenSession()) == []


def test_get_prices_ignores_fresh_cache_from_other_league(tmp_path):
    nc.save_snapshot(tmp_path, {"league": "Old", "fetched_at": 1000.0, "rates": {}, "items": {"old": {"id": "old"}}})
    fetched = {"league": "New", "fetched_at": 2000.0, "rates": {}, "items": {"new": {"id": "new"}}}
    calls = []

    def fake_fetch(league, cache_dir, **kwargs):
        calls.append(league)
        return fetched

    snap = nc.get_prices("New", tmp_path, refresh_minutes=10, now=1000.0 + 60, fetch=fake_fetch)
    assert calls == ["New"]
    assert snap is fetched


def test_get_prices_does_not_fall_back_to_other_league_cache_on_failure(tmp_path):
    nc.save_snapshot(tmp_path, {"league": "Old", "fetched_at": 1000.0, "rates": {}, "items": {"old": {"id": "old"}}})
    snap = nc.get_prices(
        "New", tmp_path, refresh_minutes=10, now=1000.0 + 60,
        fetch=lambda *a, **k: (_ for _ in ()).throw(RuntimeError("down")),
    )
    assert snap["league"] == "New"
    assert snap["items"] == {}


def test_fetch_snapshot_ignores_old_items_and_etags_from_other_league(tmp_path):
    nc.save_snapshot(tmp_path, {
        "league": "Old",
        "fetched_at": 1.0,
        "rates": {"chaos_per_div": 99.0, "exalted_per_div": 199.0},
        "items": {"old": {"id": "old", "category": "Currency", "price_div": 5.0}},
    })
    (tmp_path / "etags.json").write_text(json.dumps({"Currency": '"e1"'}), encoding="utf-8")
    session = FakeSession([FakeResponse(200, SAMPLE, headers={"ETag": '"e2"'})])
    snap = nc.fetch_snapshot("New", tmp_path, session=session, categories=["Currency"])
    assert set(snap["items"]) == {"alch"}
    assert snap["league"] == "New"
    assert snap["rates"]["chaos_per_div"] == 24.42
    assert "If-None-Match" not in session.calls[0]["headers"]
    etags = json.loads((tmp_path / "etags.json").read_text(encoding="utf-8"))
    assert etags == {"New": {"Currency": '"e2"'}}


UNIQUE_SAMPLE = {
    "lines": [
        {
            "detailsId": "temporalis-silk-robe",
            "name": "Temporalis",
            "baseType": "Silk Robe",
            "icon": "https://x/temporalis.png",
            "primaryValue": 2565,
            "listingCount": 36,
            "corrupted": False,
        },
        {
            "detailsId": "temporalis-runemastered-silk-robe",
            "name": "Temporalis",
            "baseType": "Runemastered Silk Robe",
            "icon": "https://x/temporalis2.png",
            "primaryValue": 2800,
            "listingCount": 1,
            "corrupted": False,
        },
        {
            "detailsId": "zero",
            "name": "Zero",
            "baseType": "Ring",
            "primaryValue": 0,
        },
    ]
}


def test_parse_unique_overview_extracts_unique_prices():
    items = nc.parse_unique_overview(UNIQUE_SAMPLE, "UniqueArmours")
    assert set(items) == {"temporalis-silk-robe", "temporalis-runemastered-silk-robe"}
    item = items["temporalis-silk-robe"]
    assert item["name_en"] == "Temporalis"
    assert item["base_type"] == "Silk Robe"
    assert item["price_div"] == 2565.0
    assert item["listing_count"] == 36
    assert item["category"] == "UniqueArmours"
    assert item["corrupted"] is False


def test_fetch_unique_snapshot_saves_cache_and_reuses_etag_on_304(tmp_path):
    session = FakeSession([FakeResponse(200, UNIQUE_SAMPLE, headers={"ETag": '"u1"'})])
    snap = nc.fetch_unique_snapshot(
        "Conquerors of Wraeclast",
        tmp_path,
        categories=["UniqueArmours"],
        session=session,
    )
    assert set(snap["items"]) == {"temporalis-silk-robe", "temporalis-runemastered-silk-robe"}
    assert snap["etags"] == {"UniqueArmours": '"u1"'}
    saved = nc.load_unique_snapshot(tmp_path)
    assert saved["items"] == snap["items"]

    session2 = FakeSession([FakeResponse(304)])
    snap2 = nc.fetch_unique_snapshot(
        "Conquerors of Wraeclast",
        tmp_path,
        categories=["UniqueArmours"],
        session=session2,
    )
    assert session2.calls[0]["headers"].get("If-None-Match") == '"u1"'
    assert snap2["items"] == snap["items"]


def test_get_unique_prices_uses_fresh_cache_without_network(tmp_path):
    nc.save_unique_snapshot(tmp_path, {
        "league": "L",
        "version": nc.UNIQUE_SNAPSHOT_VERSION,
        "fetched_at": 1000.0,
        "categories": ["UniqueArmours"],
        "etags": {},
        "items": {"temporalis-silk-robe": {"name_en": "Temporalis", "base_type": "Silk Robe", "price_div": 1.0}},
    })

    def boom(*a, **k):
        raise AssertionError("network must not be called")

    snap = nc.get_unique_prices("L", tmp_path, ["UniqueArmours"], max_age_minutes=30, now=1000.0 + 60, fetch=boom)
    assert "temporalis-silk-robe" in snap["items"]


def test_get_unique_prices_falls_back_to_stale_cache_on_failure(tmp_path):
    old = {
        "league": "L",
        "version": nc.UNIQUE_SNAPSHOT_VERSION,
        "fetched_at": 1000.0,
        "categories": ["UniqueArmours"],
        "etags": {},
        "items": {"temporalis-silk-robe": {"name_en": "Temporalis", "base_type": "Silk Robe", "price_div": 1.0}},
    }
    nc.save_unique_snapshot(tmp_path, old)
    snap = nc.get_unique_prices(
        "L",
        tmp_path,
        ["UniqueArmours"],
        max_age_minutes=30,
        now=1000.0 + 9999,
        fetch=lambda *a, **k: (_ for _ in ()).throw(RuntimeError("down")),
    )
    assert snap["items"] == old["items"]
