# -*- coding: utf-8 -*-
"""契约测试（W22-01~06＋N 路由）：a11y／时间线／SSE 游标／回放／私密面板可视化／决策对比；导出／排行榜／规则卡／成本／教练／场景／评分／工坊；/debug 默认无路由。"""
import json
import pathlib
import pytest
import comm as comm_mod
import web.app as W
from util import make_game
from engine import timeline, replay, commentary, counterfactual, glog
ROOT = pathlib.Path(__file__).resolve().parents[2]
def _ready(monkeypatch, tmp_path):
    from engine import database as DB
    monkeypatch.setattr(DB, "DB_PATH", tmp_path / "database.json")
    W.GAME = make_game("classic", seed=1)
    W.COMM = comm_mod.Comm()
    return W.app.test_client()
# ── W22-01 a11y ──
def test_w2201_a11y_static():
    src = (ROOT / "web" / "app.py").read_text(encoding="utf-8")
    assert "lang='zh-CN'" in src and "aria-live" in src and "<main" in src and "aria-label" in src and "type='button'" in src
    assert len(W.ROUTE_TABLE) >= 10 and len(W.A11Y_CHECKLIST) >= 5
def test_w2201_page_skeleton():
    page = W._page("T", "<pre id='x'></pre>", "")
    assert page.startswith("<!doctype html><html lang='zh-CN'>") and "<main>" in page and "</main>" in page and "<script></script>" in page
def test_w2201_route_table_covers_pages():
    for r in ("/", "/private", "/observe", "/timeline", "/replay", "/leaderboard", "/cost", "/rules", "/workshop"):
        assert r in W.ROUTE_TABLE and any(rule.rule == r for rule in W.app.url_map.iter_rules())
# ── W22-02 时间线 ──
def test_w2202_timeline_build_and_route(monkeypatch, tmp_path):
    c = _ready(monkeypatch, tmp_path)
    g = W.GAME
    g["day"] = 1
    g["speeches"].append({"day": 1, "pid": 2, "text": "你好", "tag": "发言"})
    evs = timeline.build(g)
    assert evs and all({"day", "phase", "kind", "text"} <= set(e) for e in evs)
    d = c.get("/api/timeline").get_json()
    assert d["events"] and d["cursor"] > 0
    assert isinstance(timeline.render(evs), str) and "发言" in str(evs)
def test_w2202_compare_decisions():
    base = [{"day": 1, "kind": "vote", "actor": 1, "basis": "b", "raw": "r", "parsed": 3}]
    alt = [{"day": 1, "kind": "vote", "actor": 1, "basis": "b", "raw": "r2", "parsed": 5}]
    out = timeline.compare_decisions(base, alt)
    assert out and out[0]["base"] == 3 and out[0]["alt"] == 5
# ── W22-03 SSE ──
def test_w2203_sse_disabled_json(monkeypatch, tmp_path):
    c = _ready(monkeypatch, tmp_path)
    monkeypatch.setattr(W, "SSE_ON", False)
    assert c.get("/api/sse").get_json().get("sse") == "disabled"
def test_w2203_sse_route_registered_and_cursor(monkeypatch, tmp_path):
    _ready(monkeypatch, tmp_path)
    monkeypatch.setattr(W, "SSE_ON", True)
    assert any(rule.rule == "/api/sse" for rule in W.app.url_map.iter_rules())
    g = W.GAME
    g["speeches"].append({"day": 1, "pid": 2, "text": "x", "tag": "发言"})
    cur = commentary.cursor_state(g)
    evs = commentary.public_events(g)
    assert cur > 0 and isinstance(commentary.since(evs, cur), list)
def test_w2203_backpressure_cap():
    assert commentary.SSE_MAX_EVENTS >= 1 and len(commentary.since([{"t": "speech"}] * 100, 0)) <= commentary.SSE_MAX_EVENTS
# ── W22-04 回放 ──
def test_w2204_replay_snapshot_and_route(monkeypatch, tmp_path):
    c = _ready(monkeypatch, tmp_path)
    g = W.GAME
    g["day"] = 1
    g["speeches"].append({"day": 1, "pid": 2, "text": "你好", "tag": "发言"})
    snap = replay.snapshot(g)
    assert {"board_id", "deaths", "votes", "speeches", "decisions", "timeline"} <= set(snap) and 1 in replay.days(snap)
    assert "你好" in replay.render(snap, 1)
    d = c.get("/api/replay?day=1").get_json()
    assert d["day"] == 1 and isinstance(d["render"], str) and d["days"]
def test_w2204_replay_step_incremental():
    g = make_game("classic", seed=1)
    for i in range(5):
        glog.log_decision(g, "decide", 1, basis=f"b{i}", raw="r", parsed=str(i), state={})
    snap = replay.snapshot(g)
    assert len(replay.step(snap, 2)) == 3
# ── W22-05 私密面板可视化 ──
def test_w2205_private_viz_route(monkeypatch, tmp_path):
    c = _ready(monkeypatch, tmp_path)
    d = c.get("/api/private_viz").get_json()
    assert {"diversity", "evolution", "readings"} <= set(d) and "diversity_index" in d["diversity"]
    assert d["diversity_svg"].lstrip().startswith("<svg") and d["readings_svg"].lstrip().startswith("<svg")
# ── W22-06 决策对比 ──
def test_w2206_compare_disabled(monkeypatch, tmp_path):
    c = _ready(monkeypatch, tmp_path)
    monkeypatch.setattr(W, "CF_ON", False)
    assert c.get("/api/compare").get_json() == {"compare": "disabled"}
def test_w2206_compare_enabled_with_fake(monkeypatch, tmp_path):
    c = _ready(monkeypatch, tmp_path)
    monkeypatch.setattr(W, "CF_ON", True)
    monkeypatch.setattr(counterfactual, "CF_ENABLED", True, raising=False)
    g = W.GAME
    g["day"] = 1
    glog.log_decision(g, "vote", 1, basis="b", raw="r", parsed=3)
    d = c.get("/api/compare?seat=1&override=5").get_json()
    assert d["baseline"]["decisions"] and isinstance(d["view"], list) and "decisions" in d["branch"]
# ── N 路由 ──
def test_n2203_export_routes(monkeypatch, tmp_path):
    c = _ready(monkeypatch, tmp_path)
    assert json.loads(c.get("/api/export/json").get_data(as_text=True))["board_id"] == "classic"
    assert "<" in c.get("/api/export/html").get_data(as_text=True)
    assert "#" in c.get("/api/export/md").get_data(as_text=True)
def test_n2204_leaderboard_and_profile_routes(monkeypatch, tmp_path):
    c = _ready(monkeypatch, tmp_path)
    assert isinstance(c.get("/api/leaderboard").get_json(), list)
    assert c.get("/api/profiles/无此人").get_json()
def test_n2205_rules_route(monkeypatch, tmp_path):
    c = _ready(monkeypatch, tmp_path)
    d = c.get("/api/rules").get_json()
    assert d["cards"] and {"id", "title"} <= set(d["cards"][0])
def test_n2207_cost_route(monkeypatch, tmp_path):
    c = _ready(monkeypatch, tmp_path)
    assert c.get("/api/cost").get_json()
def test_n2209_coach_route_default(monkeypatch, tmp_path):
    c = _ready(monkeypatch, tmp_path)
    assert c.get("/api/coach").get_json().get("coach") == []
def test_n2212_scenarios_route(monkeypatch, tmp_path):
    c = _ready(monkeypatch, tmp_path)
    assert isinstance(c.get("/api/scenarios").get_json()["scenarios"], list)
def test_n2202_rate_routes(monkeypatch, tmp_path):
    c = _ready(monkeypatch, tmp_path)
    monkeypatch.setattr(W, "_RATINGS", [])
    assert c.post("/api/rate", json={"stars": 3}).get_json()["ok"] is True
    assert c.post("/api/rate", json={"stars": 9}).get_json()["ok"] is False
    assert c.get("/api/ratings").get_json()["count"] == 1
def test_n2216_workshop_routes(monkeypatch, tmp_path):
    c = _ready(monkeypatch, tmp_path)
    r = c.post("/api/workshop/board", json={"name": "t", "gods": ["预言家"], "wolves": ["狼人"], "night_order": ["wolf_knife", "seer"]})
    assert r.get_json() == {"errors": []}
    assert c.post("/api/workshop/persona", json={"aggression": 1.5}).get_json()["errors"]
def test_n2215_debug_routes_absent_by_default(monkeypatch, tmp_path):
    _ready(monkeypatch, tmp_path)
    rules = {rule.rule for rule in W.app.url_map.iter_rules()}
    assert "/debug" not in rules and "/api/debug/step" not in rules and "/api/debug/fork" not in rules
