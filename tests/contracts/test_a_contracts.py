# -*- coding: utf-8 -*-
"""契约测试（A22-01~04）：统一出口 timeout=60＋退避＋熔断＋失败写 eval_meta＋trace 字段＋L-2 推理只入 trace；
分相位成本账本＋预算闸；稳定前缀逐字节稳定＋SLIM 6K＋salience 降级；TALK_MODE 默认 sequential＋Semaphore。"""
import threading
import types as _t
import pytest
from util import make_game
from agents import llm, prompts
from engine import ports, cost


def api(obj, *names):
    for n in names:
        if hasattr(obj, n):
            return getattr(obj, n)
    pytest.skip(f"契约函数未在位：{obj.__name__}.{names}（首跑地图：未验·待核）")


def _resp(content="ok", pt=10, ct=5):
    u = _t.SimpleNamespace(prompt_tokens=pt, completion_tokens=ct)
    msg = _t.SimpleNamespace(content=content, reasoning_content=None)
    return _t.SimpleNamespace(usage=u, choices=[_t.SimpleNamespace(message=msg, finish_reason="stop")])


def _client(resp):
    return _t.SimpleNamespace(chat=_t.SimpleNamespace(completions=_t.SimpleNamespace(create=lambda **k: resp)))


def _reset_breaker():
    llm._breaker.update({"fails": 0, "until": 0.0})


# ── A22-01 ──
def test_a2201_timeout_and_breaker_constants():
    """（边界）timeout=60；熔断阈值与冷却常量在位。"""
    assert api(llm, "TIMEOUT", "REQUEST_TIMEOUT") == 60
    assert api(llm, "BREAKER_FAILS", "BREAKER_THRESHOLD") >= 1 and api(llm, "BREAKER_COOLDOWN", "COOLDOWN") > 0


def test_a2201_failure_writes_eval_meta(monkeypatch):
    """（正例）provider 全失败 → 空串＋llm_failures 计数＋失败日志（不抛）。"""
    def boom(*a, **k):
        raise RuntimeError("网络故障")
    monkeypatch.setattr(llm, "_get_client", boom)
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    _reset_breaker()
    g = make_game("classic", seed=1)
    out = llm.call_llm(g, g.players[0], [{"role": "user", "content": "x"}], 0.3, 20, retries=2)
    em = g["eval_meta"]
    assert out == "" and em.get("llm_failures") == 1 and em.get("llm_failure_log")
    _reset_breaker()


def test_a2201_breaker_short_circuits(monkeypatch):
    """（正例）连续失败达阈值后熔断：冷却期内不再打 provider，返回空串。"""
    calls = {"n": 0}
    def boom(*a, **k):
        calls["n"] += 1
        raise RuntimeError("429")
    monkeypatch.setattr(llm, "_get_client", boom)
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    _reset_breaker()
    g = make_game("classic", seed=1)
    msgs = [{"role": "user", "content": "x"}]
    for _ in range(3):
        llm.call_llm(g, g.players[0], msgs, 0.3, 20, retries=1)
    assert llm._breaker_open() is True
    n = calls["n"]
    assert llm.call_llm(g, g.players[0], msgs, 0.3, 20, retries=1) == "" and calls["n"] == n
    _reset_breaker()


def test_a2201_success_trace_fields(monkeypatch):
    """（正例）成功：llm_calls 计数；trace 含 hash/model/温度/tokens/latency/finish/retries/cost。"""
    monkeypatch.setattr(llm, "_get_client", lambda *a, **k: _client(_resp()))
    g = make_game("classic", seed=1)
    out = llm.call_llm(g, g.players[0], [{"role": "user", "content": "你好"}], 0.5, 30)
    tr = g["eval_meta"]["trace"][-1]
    assert out == "ok" and g["eval_meta"]["llm_calls"] == 1
    assert {"prompt_hash", "model", "temperature", "max_tokens", "prompt_tokens", "completion_tokens", "latency_ms", "finish_reason", "retries", "cost"} <= set(tr)
    assert tr["temperature"] == 0.5 and tr["finish_reason"] == "stop" and tr["retries"] == 0


def test_a2201_l2_reasoning_only_in_trace(monkeypatch):
    """（正例·L-2）思维链只入 trace 不入输出。"""
    r = _resp("正文", pt=3, ct=2)
    r.choices[0].message.reasoning_content = "内部推理"
    monkeypatch.setattr(llm, "_get_client", lambda *a, **k: _client(r))
    g = make_game("classic", seed=1)
    out = llm.call_llm(g, g.players[0], [{"role": "user", "content": "x"}], 0.3, 20)
    assert out == "正文" and "内部推理" not in out and g["eval_meta"]["trace"][-1].get("reasoning") == "内部推理"


def test_a2201_retry_backoff_on_429(monkeypatch):
    """（边界）429 走指数退避（首退避 5 秒）；成功后熔断复位。"""
    sleeps = []
    monkeypatch.setattr(llm.time, "sleep", lambda s: sleeps.append(s))
    seq = {"n": 0}
    def flaky(*a, **k):
        seq["n"] += 1
        if seq["n"] == 1:
            raise RuntimeError("429 rate limit")
        return _client(_resp())
    monkeypatch.setattr(llm, "_get_client", flaky)
    _reset_breaker()
    g = make_game("classic", seed=1)
    out = llm.call_llm(g, g.players[0], [{"role": "user", "content": "x"}], 0.3, 20, retries=3)
    assert out == "ok" and sleeps and sleeps[0] == 5 and llm._breaker_open() is False


# ── A22-02 ──
def test_a2202_cost_ledger_by_phase(monkeypatch):
    """（正例）set_phase 登记相位 → 按相位分账；总量累计；缺相位归 other。"""
    monkeypatch.setattr(llm, "_get_client", lambda *a, **k: _client(_resp(pt=100, ct=50)))
    g = make_game("classic", seed=1)
    p = g.players[0]
    llm.set_phase("seer")
    llm.call_llm(g, p, [{"role": "user", "content": "x"}], 0.3, 20)
    llm.set_phase(None)
    llm.call_llm(g, p, [{"role": "user", "content": "y"}], 0.3, 20)
    em = g["eval_meta"]
    assert em["cost_ledger"]["seer"]["calls"] == 1 and em["cost_ledger"]["seer"]["prompt"] == 100
    assert em["cost_ledger"]["other"]["calls"] == 1 and em["token_usage"]["prompt"] == 200
    assert set(em["cost_ledger"]) == {"seer", "other"}


def test_a2202_static_prompt_size_and_cost_report():
    """（边界）静态 prompt 大小计算（layout_report）＋cost.report 读账本；空态零值；超预算告警。"""
    g = make_game("classic", seed=1)
    rep = prompts.layout_report(g, g.players[0])
    assert rep["dyn_chars"] >= 0 and rep["budget"] == 12000 and rep["slim"] is False
    assert cost.report({})["summary"]["cost"] == 0 and cost.report({})["alerts"] == []
    meta = {"token_usage": {"prompt": 50000, "completion": 12000, "calls": 1}, "cost_ledger": {"speech": {"prompt": 50000, "completion": 12000, "calls": 1, "cost": 0.074}}}
    r = cost.report(meta)
    assert r["summary"]["cost"] == 0.074 and any("告警" in a for a in r["alerts"])


def test_a2202_budget_gate_alert_levels():
    """（正例）预算闸：80% 预警无告警＋单相位 ≥50% 相位告警；低位无告警。"""
    s80 = cost.summary({"token_usage": {"prompt": 48000, "completion": 0, "calls": 1}, "cost_ledger": {"a": {"prompt": 48000, "completion": 0, "calls": 1, "cost": 0}}})
    a = cost.alert(s80)
    assert any("预警" in x for x in a) and not any("成本告警" in x for x in a) and any("相位告警" in x for x in a)
    assert cost.alert(cost.summary({"token_usage": {"prompt": 100, "completion": 100, "calls": 1}})) == []


# ── A22-03 ──
def test_a2203_stable_prefix_byte_stable():
    """（正例）稳定前缀逐字节稳定且 ≤2K；layout_report 前缀哈希为 16 位。"""
    g = make_game("classic", seed=1)
    p = g.players[0]
    s1 = prompts.stable_prefix(g, p)
    assert s1 == prompts.stable_prefix(g, p) and 0 < len(s1) <= prompts.STABLE_PREFIX_CAP
    r = prompts.layout_report(g, p)
    assert isinstance(r["prefix_hash"], str) and len(r["prefix_hash"]) == 16


def test_a2203_slim_switch_budget_6k():
    """（边界）SLIM 开：动态区 6000；关：12000（默认旧路径）；未知变体拒收。"""
    assert prompts.dyn_budget() == 12000 and prompts.SLIM is False
    assert prompts.set_variant("slim") is True and prompts.dyn_budget() == 6000 and prompts.SLIM is True
    assert prompts.set_variant("default") is True and prompts.dyn_budget() == 12000
    assert prompts.set_variant("nope") is False and prompts.variant() == "default"


def test_a2203_slim_degrade_by_salience(monkeypatch):
    """（正例）SLIM 开：含查杀/票型的行保留更久，无证据旧行先降级；关：按顺序降级（旧路径）。"""
    import config as cfg
    monkeypatch.setattr(cfg, "SPEECH_CTX_CHARS", 300)
    g = make_game("classic", seed=1)
    for i in range(6):
        g["speeches"].append({"day": 1, "pid": i + 1, "tag": "发言", "text": "长" * 200 if i == 1 else "短" * 20})
    g["speeches"][0]["text"] = "5号报验3号是查杀，票型矛盾。" * 8
    prompts.set_variant("default")
    old = prompts.speech_digest(g).split("\n")
    prompts.set_variant("slim")
    new = prompts.speech_digest(g).split("\n")
    assert len(old) == len(new) == 6
    assert "长" * 200 not in new[1], "SLIM：无证据旧行先降级"  # v22.0-snap-007 修订：原 old[1] 保留全文的断言与 300 预算自相矛盾，改查降级方向
    assert len(new[0]) > len(old[0]), "SLIM：含证据行比旧路径保留更多（旧路径先降首行）"
    prompts.set_variant("default")


# ── A22-04 ──
def test_a2204_talk_mode_default_and_semaphore():
    """（边界）TALK_MODE 默认 sequential；Semaphore 在场；timeout 与统一出口同源 60。"""
    assert ports.TALK_MODE == "sequential"
    assert isinstance(ports._SEM, type(threading.Semaphore(1)))
    assert llm.TIMEOUT == 60


def test_a2204_ask_many_equals_sequential(fake_env):
    """（正例）ask_many（默认串行）与逐座位 ask_decide 结果一致。"""
    g = make_game("classic", seed=1)
    actors = [p for p in g.players if p.alive][:4]
    out = ports.ask_many(g, actors, "guard", lambda w: "")
    assert all(out[w.id] == ports.ask_decide(g, w, "guard") for w in actors)


def test_a2204_ask_many_simultaneous(monkeypatch):
    """（正例）simultaneous：并行采集受 Semaphore 限流；键集与串行一致；不抛。"""
    monkeypatch.setattr(ports, "TALK_MODE", "simultaneous")
    g = make_game("classic", seed=1)
    actors = [p for p in g.players if p.alive][:5]
    out = ports.ask_many(g, actors, "guard", lambda w: "")
    assert set(out) == {w.id for w in actors} and all(isinstance(v, dict) for v in out.values())
