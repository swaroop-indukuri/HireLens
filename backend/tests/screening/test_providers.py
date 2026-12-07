import json

import httpx
import pytest

from app.screening.gemini import GeminiProvider
from app.screening.provider import (
    DailyLimitReached,
    MockProvider,
    ProviderError,
    RateLimitError,
)
from app.screening.resilience import CachingProvider, ThrottledProvider

OK_BODY = {
    "candidates": [
        {"finishReason": "STOP", "content": {"parts": [{"text": '{"ok": true}'}]}}
    ]
}


def cand(finish: str, parts: list) -> dict:
    return {"finishReason": finish, "content": {"parts": parts}}


def gemini(handler, **kw) -> GeminiProvider:
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return GeminiProvider("SECRET-KEY-123", "test-model", client=client, **kw)


def test_request_shape_matches_the_documented_api():
    seen = {}

    def handler(req: httpx.Request):
        seen["url"] = str(req.url)
        seen["body"] = json.loads(req.content)
        return httpx.Response(200, json=OK_BODY)

    out = gemini(handler).complete_json(system="SYS", user="USER")
    assert out == '{"ok": true}'
    assert seen["url"].startswith(
        "https://generativelanguage.googleapis.com/v1beta/models/test-model:generateContent"
    )
    assert seen["body"]["systemInstruction"]["parts"][0]["text"] == "SYS"
    assert seen["body"]["contents"][0]["parts"][0]["text"] == "USER"
    assert seen["body"]["generationConfig"]["responseMimeType"] == "application/json"


def test_thought_parts_are_not_returned():
    body = {
        "candidates": [
            {
                "finishReason": "STOP",
                "content": {"parts": [{"text": "thinking...", "thought": True}, {"text": "{}"}]},
            }
        ]
    }
    provider = gemini(lambda r: httpx.Response(200, json=body))
    assert provider.complete_json(system="s", user="u") == "{}"


def test_429_per_minute_carries_retry_delay():
    body = {
        "error": {
            "message": "Quota exceeded for requests per minute",
            "details": [
                {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "34s"},
                {
                    "@type": "type.googleapis.com/google.rpc.QuotaFailure",
                    "violations": [{"quotaId": "GenerateRequestsPerMinutePerProject"}],
                },
            ],
        }
    }
    with pytest.raises(RateLimitError) as e:
        gemini(lambda r: httpx.Response(429, json=body)).complete_json(system="s", user="u")
    assert e.value.retry_after == 34.0 and e.value.daily is False


def test_429_daily_is_detected():
    body = {
        "error": {
            "message": "Quota exceeded",
            "details": [
                {
                    "@type": "type.googleapis.com/google.rpc.QuotaFailure",
                    "violations": [{"quotaId": "GenerateRequestsPerDayPerProject-FreeTier"}],
                }
            ],
        }
    }
    with pytest.raises(RateLimitError) as e:
        gemini(lambda r: httpx.Response(429, json=body)).complete_json(system="s", user="u")
    assert e.value.daily is True


@pytest.mark.parametrize("status", [500, 503, 504])
def test_server_errors_are_transient(status):
    with pytest.raises(ProviderError) as e:
        gemini(lambda r: httpx.Response(status)).complete_json(system="s", user="u")
    assert e.value.transient


@pytest.mark.parametrize(
    "resp",
    [
        httpx.Response(400, json={"error": {"message": "bad request"}}),
        httpx.Response(403, json={"error": {"message": "forbidden"}}),
        httpx.Response(200, json={"promptFeedback": {"blockReason": "SAFETY"}}),
        httpx.Response(200, json={"candidates": []}),
        httpx.Response(200, json={"candidates": [cand("MAX_TOKENS", [{"text": "{"}])]}),
        httpx.Response(200, json={"candidates": [cand("STOP", [])]}),
    ],
)
def test_unusable_replies_raise_non_transient_errors(resp):
    with pytest.raises(ProviderError) as e:
        gemini(lambda r: resp).complete_json(system="s", user="u")
    assert not e.value.transient


def test_network_error_never_leaks_the_api_key():
    def handler(req):
        raise httpx.ConnectError("boom", request=req)

    with pytest.raises(ProviderError) as e:
        gemini(handler).complete_json(system="s", user="u")
    assert e.value.transient
    assert "SECRET-KEY-123" not in str(e.value)
    assert e.value.__cause__ is None and e.value.__suppress_context__


def test_missing_key_is_refused():
    with pytest.raises(ValueError):
        GeminiProvider("", "m")


# ---------- throttling ----------


class Flaky:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = 0

    def complete_json(self, *, system, user):
        self.calls += 1
        o = self.outcomes.pop(0)
        if isinstance(o, Exception):
            raise o
        return o


class FakeTime:
    def __init__(self):
        self.now = 0.0
        self.sleeps: list[float] = []

    def clock(self):
        return self.now

    def sleep(self, s):
        self.sleeps.append(s)
        self.now += s


def throttled(inner, rpm=6, **kw):
    t = FakeTime()
    return ThrottledProvider(inner, rpm, sleep=t.sleep, clock=t.clock, **kw), t


def test_calls_are_spaced_to_the_requested_rate():
    p, t = throttled(Flaky(["a", "b", "c"]), rpm=6)  # one call per 10 s
    for _ in range(3):
        p.complete_json(system="s", user="u")
    assert t.sleeps == [10.0, 10.0]


def test_rate_limit_is_retried_using_the_provider_delay():
    inner = Flaky([RateLimitError("slow down", retry_after=20), "ok"])
    p, t = throttled(inner)
    assert p.complete_json(system="s", user="u") == "ok"
    assert inner.calls == 2 and any(s >= 20 for s in t.sleeps)


def test_transient_errors_back_off_exponentially():
    inner = Flaky([ProviderError("x", transient=True)] * 2 + ["ok"])
    p, t = throttled(inner, base_backoff=4.0)
    assert p.complete_json(system="s", user="u") == "ok"
    backoffs = [s for s in t.sleeps if s in (4.0, 8.0)]
    assert backoffs == [4.0, 8.0]


def test_daily_limit_stops_immediately_without_retrying():
    inner = Flaky([RateLimitError("daily", daily=True), "never"])
    p, _ = throttled(inner)
    with pytest.raises(DailyLimitReached):
        p.complete_json(system="s", user="u")
    assert inner.calls == 1


def test_endless_rate_limiting_ends_as_daily_limit_reached():
    inner = Flaky([RateLimitError("slow", retry_after=1)] * 4)
    p, _ = throttled(inner, max_retries=3)
    with pytest.raises(DailyLimitReached):
        p.complete_json(system="s", user="u")
    assert inner.calls == 4


def test_non_transient_error_is_not_retried():
    inner = Flaky([ProviderError("bad request"), "never"])
    p, _ = throttled(inner)
    with pytest.raises(ProviderError):
        p.complete_json(system="s", user="u")
    assert inner.calls == 1


# ---------- caching and resume ----------


def test_cache_returns_stored_reply_and_survives_restart(tmp_path):
    path = tmp_path / "cache.jsonl"
    inner = MockProvider(["first", "second"])
    c1 = CachingProvider(inner, path, "m")
    assert c1.complete_json(system="s", user="one") == "first"
    assert c1.complete_json(system="s", user="one") == "first"  # cached
    assert len(inner.calls) == 1 and (c1.hits, c1.misses) == (1, 1)

    inner2 = MockProvider(["second"])
    c2 = CachingProvider(inner2, path, "m")  # a new process
    assert c2.complete_json(system="s", user="one") == "first"
    assert c2.complete_json(system="s", user="two") == "second"
    assert len(inner2.calls) == 1


def test_cache_is_keyed_by_model_and_prompt(tmp_path):
    path = tmp_path / "c.jsonl"
    CachingProvider(MockProvider(["a"]), path, "model-1").complete_json(system="s", user="u")
    other = MockProvider(["b"])
    assert CachingProvider(other, path, "model-2").complete_json(system="s", user="u") == "b"


def test_half_written_last_line_is_ignored(tmp_path):
    path = tmp_path / "c.jsonl"
    c = CachingProvider(MockProvider(["a"]), path, "m")
    c.complete_json(system="s", user="u")
    with path.open("a") as f:
        f.write('{"key": "abc", "rep')  # simulated crash
    assert len(CachingProvider(MockProvider(), path, "m")) == 1


def test_failed_calls_are_not_cached(tmp_path):
    path = tmp_path / "c.jsonl"
    c = CachingProvider(Flaky([ProviderError("boom"), "fine"]), path, "m")
    with pytest.raises(ProviderError):
        c.complete_json(system="s", user="u")
    assert c.complete_json(system="s", user="u") == "fine"
