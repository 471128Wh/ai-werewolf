# -*- coding: utf-8 -*-
"""混沌（A22-01）：随机故障与持续故障下统一出口的不变量。"""
import random
import types as _t
from util import make_game
from agents import llm
_BREAK = lambda: llm._breaker.update({"fails": 0, "until": 0.0})  # noqa: E731
_MSGS = [{"role": "user", "content": "x"}]
def _client(resp):
    return _t.SimpleNamespace(chat=_t.SimpleNamespace(completions=_t.SimpleNamespace(create=lambda **k: resp)))
def _ok(pt=10, ct=5):
    u = _t.SimpleNamespace(prompt_tokens=pt, completion_tokens=ct)
    return _t.SimpleNamespace(usage=u, choices=[_t.SimpleNamespace(message=_t.SimpleNamespace(content="ok", reasoning_content=None), finish_reason="stop")])
def test_chaos_breaker_opens_then_recovers(monkeypatch):
    calls = {"n": 0}
    def boom(*a, **k):
        calls["n"] += 1
        raise RuntimeError("503")
    monkeypatch.setattr(llm, "_get_client", boom)
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    _BREAK()
    thr = getattr(llm, "BREAKER_FAILS", getattr(llm, "BREAKER_THRESHOLD", 3))
    g = make_game("classic", seed=1)
    outs = [llm.call_llm(g, g.players[0], _MSGS, 0.3, 20, retries=1) for _ in range(5)]
    assert outs == [""] * 5 and llm._breaker_open() is True
    assert calls["n"] == thr, "冷却期内不再打 provider"
    monkeypatch.setattr(llm, "_get_client", lambda *a, **k: _client(_ok()))
    llm._breaker["until"] = 0.0  # 手动到期（不 sleep）
    assert llm.call_llm(g, g.players[0], _MSGS, 0.3, 20, retries=1) == "ok" and llm._breaker_open() is False
    _BREAK()
def test_chaos_random_failures_never_raise_ledger_consistent(monkeypatch):
    rng = random.Random(7)
    calls = {"n": 0}
    def flaky(*a, **k):
        calls["n"] += 1
        if rng.random() < 0.5:
            raise RuntimeError("429 rate")
        return _client(_ok(pt=rng.randint(1, 50), ct=rng.randint(1, 20)))
    monkeypatch.setattr(llm, "_get_client", flaky)
    sleeps = []
    monkeypatch.setattr(llm.time, "sleep", lambda s: sleeps.append(s))
    _BREAK()
    g = make_game("classic", seed=1)
    outs = [llm.call_llm(g, g.players[0], [{"role": "user", "content": str(i)}], 0.3, 20, retries=3) for i in range(12)]
    em = g["eval_meta"]
    assert all(isinstance(o, str) for o in outs) and em["llm_calls"] >= 1
    assert all(t["cost"] >= 0 and 0 <= t["retries"] < 3 for t in em["trace"])
    assert set(sleeps) <= {2, 5, 10, 15} and calls["n"] <= 12 * 3
    _BREAK()
def test_chaos_backoff_monotonic_on_429(monkeypatch):
    sleeps = []
    monkeypatch.setattr(llm.time, "sleep", lambda s: sleeps.append(s))
    def always429(*a, **k):
        raise RuntimeError("429 rate limit")
    monkeypatch.setattr(llm, "_get_client", always429)
    _BREAK()
    g = make_game("classic", seed=1)
    assert llm.call_llm(g, g.players[0], _MSGS, 0.3, 20, retries=4) == ""
    assert sleeps == [5, 10, 15]
    _BREAK()
