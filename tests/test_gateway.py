from datetime import datetime, timezone

import pytest

from elicit.config import load_config
from elicit.gateway import BudgetExceeded, Gateway, salted
from elicit.pricing import call_cost, deepseek_is_peak

CONFIG = load_config()


def counting_responder():
    calls = []

    def respond(model, messages, options):
        calls.append(model.alias)
        return f"reply {len(calls)}"

    return respond, calls


def test_cache_returns_the_same_response(tmp_path):
    respond, calls = counting_responder()
    gateway = Gateway(CONFIG, db_path=tmp_path / "g.sqlite", mock=respond)
    messages = [{"role": "user", "content": "hello"}]
    first = gateway.text("deepseek-flash", messages, temperature=0)
    second = gateway.text("deepseek-flash", messages, temperature=0)
    assert first == second and len(calls) == 1


def test_salt_bypasses_the_cache(tmp_path):
    respond, calls = counting_responder()
    gateway = Gateway(CONFIG, db_path=tmp_path / "g.sqlite", mock=respond)
    messages = [{"role": "user", "content": "hello"}]
    gateway.text("deepseek-flash", messages)
    with salted("retry-2"):
        gateway.text("deepseek-flash", messages)
    assert len(calls) == 2


def test_client_shim_resolves_aliases(tmp_path):
    respond, calls = counting_responder()
    gateway = Gateway(CONFIG, db_path=tmp_path / "g.sqlite", mock=respond)
    reply = gateway.client().chat.completions.create(
        model="gpt-6.1-terra", messages=[{"role": "user", "content": "x"}], reasoning_effort="high"
    )
    assert reply.choices[0].message.content == "reply 1"
    assert calls == ["gpt-6.1-terra"]


def test_repeated_request_on_a_client_skips_the_cache(tmp_path):
    respond, calls = counting_responder()
    gateway = Gateway(CONFIG, db_path=tmp_path / "g.sqlite", mock=respond)
    request = {"model": "deepseek-flash", "messages": [{"role": "user", "content": "judge this"}]}

    client = gateway.client()
    first = client.chat.completions.create(**request).choices[0].message.content
    retry = client.chat.completions.create(**request).choices[0].message.content
    assert (first, retry) == ("reply 1", "reply 2")

    # a fresh client (a new evaluation run) is served from the cache again
    again = gateway.client().chat.completions.create(**request).choices[0].message.content
    assert again == "reply 1" and len(calls) == 2


def test_thinking_is_disabled_for_every_provider():
    deepseek = Gateway._normalise(CONFIG.model("deepseek-flash"), {"max_completion_tokens": 10})
    assert deepseek["extra_body"] == {"thinking": {"type": "disabled"}}
    assert deepseek["max_tokens"] == 10 and "reasoning_effort" not in deepseek
    openai = Gateway._normalise(CONFIG.model("gpt-6.1-terra"), {"reasoning_effort": "high", "max_tokens": 5})
    assert openai["reasoning_effort"] == "none" and openai["max_completion_tokens"] == 5


def test_budget_cap_blocks_new_calls(tmp_path):
    gateway = Gateway(CONFIG, db_path=tmp_path / "g.sqlite")
    gateway._store.log(
        ts="now", provider="openai", model="gpt-6.1-terra", tag="", prompt_tokens=0,
        cached_tokens=0, cache_write_tokens=0, completion_tokens=0,
        cost=CONFIG.budget["openai"], from_cache=0,
    )
    with pytest.raises(BudgetExceeded):
        gateway.complete("gpt-6.1-terra", [{"role": "user", "content": "x"}])


def test_deepseek_peak_window():
    assert deepseek_is_peak(datetime(2026, 12, 14, 7, 30, tzinfo=timezone.utc))      # Monday
    assert not deepseek_is_peak(datetime(2026, 12, 14, 12, 0, tzinfo=timezone.utc))
    assert not deepseek_is_peak(datetime(2026, 12, 13, 7, 30, tzinfo=timezone.utc))  # Sunday


def test_costs():
    peak = datetime(2026, 12, 14, 7, 30, tzinfo=timezone.utc)
    off = datetime(2026, 12, 14, 12, 0, tzinfo=timezone.utc)
    full = call_cost("deepseek", "deepseek-flash", 1_000_000, 0, 0, moment=peak)
    assert full == pytest.approx(0.30)
    assert call_cost("deepseek", "deepseek-flash", 1_000_000, 0, 0, moment=off) == pytest.approx(0.15)
    # cached and cache-write tokens are priced separately on OpenAI
    usd = call_cost("openai", "gpt-6.1-terra", 1_000_000, 500_000, 0, cache_write_tokens=500_000)
    assert usd == pytest.approx(0.05 + 0.625)
