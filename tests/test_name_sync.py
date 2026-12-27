import json

from pricelens import name_sync
from pricelens.app import PriceEngine
from pricelens.dictionary import Dictionary


class FakeResponse:
    def __init__(self, status_code=200, text="", content=None):
        self.status_code = status_code
        self.text = text
        self.content = content if content is not None else text.encode("utf-8")


class FakeSession:
    def __init__(self, routes):
        self.routes = routes
        self.urls = []

    def get(self, url, headers=None, timeout=None):
        self.urls.append(url)
        if url in self.routes:
            return self.routes[url]
        if url.endswith(".webp"):
            return FakeResponse(200, content=b"WEBP")
        return FakeResponse(404, text="not found")


def test_sync_missing_names_adds_name_icon_and_skips_existing(tmp_path):
    (tmp_path / "ru_names.json").write_text(
        json.dumps(
            {"items": {"old": {"name_en": "Old Orb", "name_ru": "Старая сфера"}}},
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    html = (
        "<html><head><title>Новый предмет - PoE2DB, Path of Exile Wiki ru</title>"
        '<meta property="og:image" content="https://cdn.poe2db.tw/image/New.webp">'
        "</head></html>"
    )
    session = FakeSession(
        {
            "https://poe2db.tw/ru/New_Item": FakeResponse(200, text=html),
            "https://cdn.poe2db.tw/image/New.webp": FakeResponse(200, content=b"WEBP"),
        }
    )
    items = {
        "old": {"name_en": "Old Orb"},
        "new-id": {"name_en": "New Item"},
        "missing": {"name_en": "Missing Item"},
    }
    attempted = set()
    added = name_sync.sync_missing_names(
        tmp_path, items, attempted=attempted, session=session, sleep=lambda _: None
    )
    assert added == 1
    data = json.loads((tmp_path / "ru_names.json").read_text(encoding="utf-8"))
    assert data["items"]["old"]["name_ru"] == "Старая сфера"
    assert data["items"]["new-id"]["name_ru"] == "Новый предмет"
    assert data["items"]["new-id"]["name_en"] == "New Item"
    assert data["items"]["new-id"]["icon_url"] == "https://cdn.poe2db.tw/image/New.webp"
    assert "missing" not in data["items"]
    assert (tmp_path / "icons" / "new-id.webp").read_bytes() == b"WEBP"
    assert {"new-id", "missing"} <= attempted
    # Повторный вызов не дёргает poe2db ни для существующего, ни для ненайденного
    before = len(session.urls)
    again = name_sync.sync_missing_names(
        tmp_path, items, attempted=attempted, session=session, sleep=lambda _: None
    )
    assert again == 0
    assert len(session.urls) == before


def test_price_engine_refresh_loads_new_names_into_dictionary(tmp_path, monkeypatch):
    (tmp_path / "ru_names.json").write_text(
        json.dumps(
            {"items": {"old": {"name_en": "Old Orb", "name_ru": "Старая сфера"}}},
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    new_snap = {
        "league": "L",
        "fetched_at": 200.0,
        "rates": {"chaos_per_div": 1.0, "exalted_per_div": 2.0},
        "items": {"new-id": {"id": "new-id", "name_en": "New Item", "price_div": 1.0}},
    }
    monkeypatch.setattr("pricelens.app.get_prices", lambda *a, **k: new_snap)
    monkeypatch.setattr(
        "pricelens.app.get_unique_prices", lambda *a, **k: {"league": "L", "items": {}}
    )

    def fake_sync(cache_dir, items, attempted=None, **kwargs):
        names = json.loads((tmp_path / "ru_names.json").read_text(encoding="utf-8"))
        names["items"]["new-id"] = {"name_en": "New Item", "name_ru": "Новый предмет"}
        (tmp_path / "ru_names.json").write_text(
            json.dumps(names, ensure_ascii=False), encoding="utf-8"
        )
        return 1

    monkeypatch.setattr("pricelens.app.sync_missing_names", fake_sync)
    eng = PriceEngine({"league": "L", "refresh_minutes": 10}, tmp_path)
    eng.dictionary = Dictionary.from_cache_dir(tmp_path)
    eng.snapshot = {"league": "L", "fetched_at": 100.0, "rates": {}, "items": {}}
    assert eng.refresh_now() is True
    assert eng.dictionary.lookup("Новый предмет") == [("new-id", 1.0)]
    assert eng.dictionary.name_ru("new-id") == "Новый предмет"
