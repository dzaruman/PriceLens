import threading
import time

from pricelens import trade_client as tc


class FakeResponse:
    def __init__(self, status_code, payload=None, headers=None):
        self.status_code = status_code
        self._payload = payload
        self.headers = headers or {}

    def json(self):
        return self._payload


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def _next(self, method, url, kwargs):
        self.calls.append({"method": method, "url": url, **kwargs})
        return self.responses.pop(0)

    def post(self, url, **kwargs):
        return self._next("POST", url, kwargs)

    def get(self, url, **kwargs):
        return self._next("GET", url, kwargs)


def test_search_sends_query_and_sort_and_parses_response():
    session = FakeSession([FakeResponse(200, {"id": "abc", "total": 7, "result": ["1", "2"]})])
    client = tc.TradeClient(session=session, league="Conquerors of Wraeclast")
    query = {"status": {"option": "online"}, "name": "The Eternal Spark"}
    data = client.search(query)
    assert data["id"] == "abc"
    assert len(session.calls) == 1
    call = session.calls[0]
    assert call["method"] == "POST"
    assert call["url"] == "https://www.pathofexile.com/api/trade2/search/poe2/Conquerors%20of%20Wraeclast"
    assert call["json"] == {"query": query, "sort": {"price": "asc"}}
    assert "Cookie" not in call["headers"]
    assert call["headers"]["User-Agent"] == tc.USER_AGENT


def test_search_does_not_send_session_cookie():
    session = FakeSession([FakeResponse(200, {"id": "abc"})])
    client = tc.TradeClient(session=session, league="Standard")
    client.search({"status": {"option": "online"}})
    assert "Cookie" not in session.calls[0]["headers"]


def test_fetch_builds_comma_separated_ids_and_query_param():
    session = FakeSession([FakeResponse(200, {"result": [{"id": "1"}, "bad"]})])
    client = tc.TradeClient(session=session, league="Standard")
    rows = client.fetch(["1", "2", "3"], "qid")
    assert rows == [{"id": "1"}]
    call = session.calls[0]
    assert call["method"] == "GET"
    assert call["url"] == "https://www.pathofexile.com/api/trade2/fetch/1,2,3"
    assert call["params"] == {"query": "qid"}


def test_fetch_splits_more_than_ten_ids_into_chunks():
    session = FakeSession([
        FakeResponse(200, {"result": [{"id": "1"}]}),
        FakeResponse(200, {"result": [{"id": "11"}]}),
    ])
    client = tc.TradeClient(session=session, league="Standard")
    ids = [str(index) for index in range(1, 21)]
    rows = client.fetch(ids, "qid")
    assert rows == [{"id": "1"}, {"id": "11"}]
    assert session.calls[0]["url"].endswith("/fetch/1,2,3,4,5,6,7,8,9,10")
    assert session.calls[1]["url"].endswith("/fetch/11,12,13,14,15,16,17,18,19,20")


def test_trade_client_hosts_follow_game_language():
    session = FakeSession([FakeResponse(200, {"id": "abc", "total": 1, "result": []})])
    client = tc.TradeClient(session=session, league="Standard", trade_host="ru.pathofexile.com")
    client.search({"status": {"option": "online"}})
    assert session.calls[0]["url"] == "https://ru.pathofexile.com/api/trade2/search/poe2/Standard"
    assert tc.resolve_trade_host("auto", "ru") == "ru.pathofexile.com"
    assert tc.resolve_trade_host("www", "ru") == "ru.pathofexile.com"
    assert tc.resolve_trade_host("ru", "en") == "www.pathofexile.com"
    assert tc.resolve_trade_host("auto", "en") == "www.pathofexile.com"
    assert tc.search_url("Standard", "abc", "ru.pathofexile.com") == (
        "https://ru.pathofexile.com/trade2/search/poe2/Standard/abc"
    )
    assert tc.resolve_site_host("ru") == "ru.pathofexile.com"
    assert tc.resolve_site_host("en") == "www.pathofexile.com"
    assert tc.search_url("Standard", "abc", language="ru") == (
        "https://ru.pathofexile.com/trade2/search/poe2/Standard/abc"
    )
    assert tc.search_url("Standard", "abc", language="en") == (
        "https://www.pathofexile.com/trade2/search/poe2/Standard/abc"
    )


class BarrierSession:
    def __init__(self, barrier):
        self.barrier = barrier
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append(url)
        self.barrier.wait(timeout=1.0)
        chunk = url.rsplit("/", 1)[-1].split(",")
        return FakeResponse(200, {"result": [{"id": chunk[0]}]})


def test_fetch_runs_chunks_concurrently_and_reports_progress():
    barrier = threading.Barrier(2)
    session = BarrierSession(barrier)
    client = tc.TradeClient(session=session, league="Standard")
    ids = [str(index) for index in range(1, 21)]
    progress = []
    rows = client.fetch(
        ids,
        "qid",
        concurrent=True,
        on_chunk=lambda index, result, count: progress.append((index, [row["id"] for row in result], count)),
    )
    assert rows == [{"id": "1"}, {"id": "11"}]
    assert sorted(progress) == [(0, ["1"], 2), (1, ["11"], 2)]
    assert len(session.calls) == 2


def test_search_retries_on_429_using_retry_after():
    session = FakeSession([
        FakeResponse(429, headers={"Retry-After": "1"}),
        FakeResponse(200, {"id": "ok", "total": 1, "result": []}),
    ])
    sleeps = []
    client = tc.TradeClient(session=session, league="Standard", sleep=sleeps.append)
    data = client.search({"status": {"option": "online"}})
    assert data["id"] == "ok"
    assert 1 in sleeps


def test_search_fails_fast_on_rate_limit_without_long_sleep():
    session = FakeSession([FakeResponse(429, {"error": {"message": "Rate limit exceeded"}})])
    sleeps = []
    client = tc.TradeClient(session=session, league="Standard", sleep=sleeps.append)
    assert client.search({"status": {"option": "online"}}) is None
    assert client.last_error == "rate_limited"
    assert sleeps == []


def test_search_reports_rate_limit_wait_seconds_from_body():
    payload = {"error": {"code": 3, "message": "Rate limit exceeded; Please wait 1022 seconds before trying again."}}
    session = FakeSession([FakeResponse(429, payload)])
    client = tc.TradeClient(session=session, league="Standard", sleep=lambda _s: None)
    assert client.search({"status": {"option": "online"}}) is None
    assert client.last_error == "rate_limited:1022"
    assert tc.rate_limit_seconds(client.last_error) == 1022
    assert tc.format_rate_limit_wait(1022, "ru") == "17 мин 2 с"
    assert tc.format_rate_limit_wait(1022, "en") == "17m 2s"


def test_search_returns_none_on_http_error():
    session = FakeSession([FakeResponse(400, {"error": "bad"})])
    client = tc.TradeClient(session=session, league="Standard")
    assert client.search({"status": {"option": "online"}}) is None
    assert client.last_error == "http_400"
    assert tc.search_url("Conquerors of Wraeclast", "abc") == (
        "https://www.pathofexile.com/trade2/search/poe2/Conquerors%20of%20Wraeclast/abc"
    )


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def clock(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


def test_rate_limiter_respects_min_interval_and_retry_after():
    fc = FakeClock()
    limiter = tc.RateLimiter(min_interval=0.5, sleep=fc.sleep, clock=fc.clock)
    limiter.wait()
    assert fc.now == 0.0
    limiter.wait()
    assert fc.now == 0.5
    limiter.update({"Retry-After": "3"})
    limiter.wait()
    assert fc.now >= 3.0


def test_rate_limiter_honours_windowed_rule_from_headers():
    fc = FakeClock()
    limiter = tc.RateLimiter(min_interval=0.0, sleep=fc.sleep, clock=fc.clock)
    limiter.update({"X-Rate-Limit-Rules": "Ip", "X-Rate-Limit-Ip": "2:10:30", "X-Rate-Limit-Ip-State": "1:10:0"})
    limiter.wait()
    limiter.wait()
    limiter.wait()
    assert fc.now >= 10.0


def test_rate_limiter_reads_penalty_timeout_from_state():
    fc = FakeClock()
    limiter = tc.RateLimiter(min_interval=0.0, sleep=fc.sleep, clock=fc.clock)
    limiter.update({"X-Rate-Limit-Rules": "Ip", "X-Rate-Limit-Ip-State": "3:6:12"})
    limiter.wait()
    assert fc.now >= 12.0
