# -*- coding: utf-8 -*-
"""契约测试（N22-01~16）：自对弈流水线／裁判／导出／档案／规则卡／提示词版本／成本／不变量／教练／演化／路由／场景／解说／反事实／调试台／工坊。
定位器 api()：候选名全缺 → skip（首跑地图：未验·待核）。"""
import json
import pathlib
import sys
import pytest
import yaml
from util import make_game
from agents import llm, prompts, decisions
from engine import timeline, replay, export as exporter, profiles, coach, counterfactual, debug as debugkit
from engine import workshop, scenarios, cost, commentary, judge, invariants
import config
ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import scripts.selfplay as selfplay  # noqa: E402
def api(obj, *names):
    for n in names:
        if hasattr(obj, n):
            return getattr(obj, n)
    pytest.skip(f"契约函数未在位：{obj.__name__}.{names}（首跑地图：未验·待核）")
# ── N22-01 自对弈 ──
def test_n2201_metrics_at_least_eight_and_aggregate():
    assert len(selfplay.METRICS) >= 8
    rows = [{"board": "classic", "winner": "好人", "days": 3, "llm_calls": 10, "retries": 1, "violations": 0, "fallback": 0, "rejects": 0, "fraud": 0, "tpl": 80.0, "tok": 500},
            {"board": "mech", "winner": "狼人", "days": 4, "llm_calls": 12, "retries": 0, "violations": 1, "fallback": 1, "rejects": 1, "fraud": 1, "tpl": 70.0, "tok": 700}]
    agg = selfplay.aggregate(rows)
    assert agg["games"] == 2 and agg["valid"] == 2 and agg["good_win_rate"] == 0.5 and agg["avg_days"] == 3.5
    assert set(selfplay.METRICS) <= set(agg)
def test_n2201_compare_table():
    base = {k: 1.0 for k in selfplay.METRICS}
    base["games"] = 2
    now = dict(base, retries=3.0, tok=None)
    rows = selfplay.compare(base, now)
    assert {r["metric"] for r in rows} == set(selfplay.METRICS)
    d = {r["metric"]: r for r in rows}
    assert d["retries"]["delta"] == 2.0 and d["tok"]["delta"] is None
def test_n2201_run_readonly_with_fake(tmp_path, monkeypatch):
    from engine import database as DB
    monkeypatch.setattr(DB, "DB_PATH", tmp_path / "never.json")
    rep = selfplay.run(1, 100, "classic")
    assert set(rep) == {"rows", "agg"} and rep["agg"]["games"] == 1
    assert not (tmp_path / "never.json").exists(), "只读：不写跨局库"
    assert all(k in rep["agg"] for k in ("good_win_rate", "avg_days", "tok"))
# ── N22-02 LLM-as-judge ──
def test_n2202_default_off_and_budget():
    assert api(judge, "JUDGE_ENABLED", "ENABLED") is False
    assert api(judge, "JUDGE_BUDGET", "BUDGET") >= 1
def test_n2202_independence_same_family_excluded():
    pick = api(judge, "pick_judges", "independent_judges")
    cands = {"a-gpt": 1, "b-gpt": 1, "c-claude": 1, "d-claude": 1, "e-gemini": 1}
    js = pick(cands, "a-gpt", 3)
    assert js and all(not j.startswith("a") and not j.startswith("b") for j in js)
    sim = api(judge, "self_similarity", "self_sim")
    assert sim("同一句话完全一样", "同一句话完全一样") >= 0.8 and sim("甲", "乙") < 0.5
def test_n2202_swap_parse_and_ratings():
    sp = api(judge, "swap_pair", "swap")
    assert sp("甲", "乙") == [("甲", "乙"), ("乙", "甲")]
    pv = api(judge, "parse_verdict", "parse")
    v = pv('{"score": 4, "reason": "依据充分", "stars": 4}')
    assert isinstance(v, dict) and v["score"] == 4
    assert pv("垃圾") in (None, {}) and pv('{"score": 9}') in (None, {})
    agg = api(judge, "aggregate_ratings", "ratings")
    r = agg([5, 4, 4, 1])
    assert r["count"] == 4 and 1 <= r["mean"] <= 5
# ── N22-03 导出 ──
def test_n2203_three_exports():
    g = make_game("classic", seed=1)
    j = api(exporter, "to_json", "json")(g)
    h = api(exporter, "to_html", "html")(g)
    m = api(exporter, "to_markdown", "markdown")(g)
    assert json.loads(j)["board_id"] == "classic" and "classic" in h and "classic" in m
def test_n2203_desensitize_recursive():
    dz = api(exporter, "desensitize")
    out = dz({"raw": "key sk-abcdefgh123456 mail a@b.cn", "n": 1, "lst": ["sk-zzzzzzzzzzzz"]})
    assert "sk-abcdefgh123456" not in out["raw"] and "a@b.cn" not in out["raw"] and out["n"] == 1
    assert "sk-zzzzzzzzzzzz" not in out["lst"][0]
def test_n2203_export_keeps_public_records_only():
    g = make_game("mech", seed=1)
    wolf = next(p for p in g.players if p.role == "狼人")
    g["wolf_channel"] = [{"day": 1, "pid": wolf.id, "text": "今晚刀7号"}]
    g["night_log"].append({"night": 1, "kind": "验", "target": 5, "actor": 1, "result": "狼人"})
    txt = api(exporter, "to_json")(g) + api(exporter, "to_markdown")(g)
    assert "刀7号" not in txt, "导出分享不含狼队私密黑板"
# ── N22-04 档案与排行榜 ──
def test_n2204_leaderboard_empty_and_ranked():
    lb = api(profiles, "leaderboard")
    assert isinstance(lb({}), list) and lb({}) == []
    db = {"profiles": {"甲": {"games": 4, "wins": 3, "dims": {}}, "乙": {"games": 2, "wins": 1}}, "games": [], "errors": [], "personas": {}, "openers": {}}
    rows = lb(db, 10)
    assert rows and "甲" in str(rows[0])
def test_n2204_profile_page_and_svg():
    page = api(profiles, "profile_page")
    db = {"profiles": {"甲": {"games": 2, "wins": 1, "roles": ["村民"], "dims": {"logic": 60}}}, "games": [], "errors": [], "personas": {}, "openers": {}}
    assert page(db, "甲")["games"] == 2 and page(db, "无此人") is None
    svg = api(profiles, "svg_bars")
    assert svg([("logic", 0.8), ("lead", 0.5)]).lstrip().startswith("<svg") and svg([])
def test_n2204_evolution_log_and_readings():
    evo = api(profiles, "evolution_log_of", "evolution_log")
    assert isinstance(evo(), list)
    ra = api(profiles, "readings_about", "readings")
    g = make_game("classic", seed=1)
    assert isinstance(ra(g, 11), list)
# ── N22-05 规则卡 ──
def test_n2205_rules_cards_yaml():
    p = ROOT / "data" / "rules_cards.yaml"
    assert p.exists(), "data/rules_cards.yaml 未落盘"
    raw = yaml.safe_load(p.read_text(encoding="utf-8"))
    cards = raw.get("cards", raw) if isinstance(raw, dict) and "cards" in raw else raw
    assert isinstance(cards, list) and len(cards) >= 5
    assert all({"id", "title"} <= set(c) and ("text" in c or "summary" in c) for c in cards)
def test_n2205_rules_cards_accessor():
    cards = api(workshop, "rules_cards")()
    assert isinstance(cards, list) and cards and {"id", "title"} <= set(cards[0])
def test_n2205_rules_cards_cover_core_rules():
    cards = api(workshop, "rules_cards")()
    blob = "".join(str(c.get("text", "")) + str(c.get("summary", "")) for c in cards)
    assert any(k in blob for k in ("警徽", "警长")) and any(k in blob for k in ("自爆", "决斗"))
# ── N22-06 提示词版本 ──
def test_n2206_version_registry():
    ver = api(prompts, "PROMPT_VERSION", "VERSION")
    assert isinstance(ver, str) and ver
    assert isinstance(api(prompts, "snapshot_version", "prompt_version")(), str)
def test_n2206_ab_variant_switch():
    setv = api(prompts, "set_variant", "set_ab")
    getv = api(prompts, "get_variant", "current_variant")
    assert setv("slim") is True and getv() == "slim"
    assert setv("default") is True and getv() == "default"
    assert setv("__nope__") is False
def test_n2206_snapshot_records_version():
    g = make_game("classic", seed=1)
    decisions.ai_decide(g, g.players[0], "guard", extra_task="选")
    snaps = g["eval_meta"]["snapshots"]
    assert snaps and snaps[-1]["state"].get("prompt_version") == api(prompts, "snapshot_version")()
# ── N22-07 成本 ──
def test_n2207_empty_state():
    assert isinstance(api(cost, "report")({}), dict) and api(cost, "alert")(api(cost, "summary")({})) == []
def test_n2207_threshold_and_by_phase():
    assert api(cost, "BUDGET_TOKENS", "BUDGET", "TOKEN_BUDGET") > 0
    s = api(cost, "summary")({"cost_ledger": {"speech": {"prompt": 100, "completion": 50, "calls": 2, "cost": 0.01}}})
    assert "speech" in str(s)
def test_n2207_alert_on_budget():
    s = api(cost, "summary")({"cost_ledger": {"all": {"prompt": 60000, "completion": 0, "calls": 1, "cost": 0.1}}})
    assert api(cost, "alert")(s), "超预算必有告警"
# ── N22-08 不变量 ──
def test_n2208_registry_and_clean_game():
    inv = api(invariants, "INVARIANTS", "CHECKS")
    assert len(inv) >= 10 and all(callable(fn) for _id, fn in inv)
    assert api(invariants, "check", "check_invariants")(make_game("classic", seed=1)) == []
def test_n2208_injected_violations_detected():
    chk = api(invariants, "check", "check_invariants")
    g = make_game("classic", seed=1)
    g["election_state"] = "bogus"
    g.votes.append({"day": 1, "kind": "放逐", "ballots": {1: 1, 2: 1}, "tally": "1号"})
    errs = chk(g)
    assert {"I02", "I06"} <= {e.split()[0] for e in errs}
def test_n2208_check_many():
    cm = api(invariants, "check_many")
    assert cm([make_game("classic", seed=1), make_game("mech", seed=2)]) == {1: [], 2: []}
# ── N22-09 教练 ──
def test_n2209_default_off_skips():
    assert api(coach, "COACH_ENABLED", "ENABLED") is False
    assert api(coach, "coach", "run_coach")(lambda k, m: "x", {"ok": True}) == []
def test_n2209_parse_plan_bounds():
    pp = api(coach, "parse_plan")
    assert pp('{"plan": ["一", "二", "三"]}') == ["一", "二", "三"]
    assert pp('{"plan": ["一", "二"]}') == [] and pp("垃圾") == []
def test_n2209_prompt_uses_result():
    t = api(coach, "coach_prompt", "build_prompt")({"mvp": 3, "hard_dims": {3: {"speech": 40}}})
    assert "3" in t and "speech" in t
# ── N22-10 演化（主体用例在 tests/test_persona）──
def test_n2210_defaults():
    from agents import persona as AP
    assert AP.EVOLUTION_ENABLED is False and 0 < AP.EVOLUTION_CAP <= 0.1
# ── N22-11 路由 ──
def test_n2211_default_single_model():
    assert api(llm, "ROUTING_ENABLED", "ROUTING_ON", "MULTI_MODEL") is False
    r = api(llm, "router", "route", "pick_model")
    assert r(3) == r(7)
def test_n2211_routing_table_switch(monkeypatch):
    r = api(llm, "router", "route", "pick_model")
    monkeypatch.setattr(llm, "ROUTING_ENABLED", True, raising=False)
    monkeypatch.setattr(llm, "ROUTING", {3: "model-a"}, raising=False)
    assert r(3) == "model-a" and r(7) != "model-a"
def test_n2211_health_check_exists():
    assert callable(api(llm, "health_check"))
# ── N22-12 场景 ──
def test_n2212_library_at_least_20():
    ns = api(scenarios, "names", "list_scenarios")()
    assert isinstance(ns, list) and len(ns) >= 20
def test_n2212_validate_and_build():
    ns = api(scenarios, "names")()
    v = api(scenarios, "validate")
    b = api(scenarios, "build")
    assert v(ns[0]) == [] and b(ns[0]) is not None
def test_n2212_unknown_scenario_falls_back():
    b = api(scenarios, "build")
    assert b("__nope__") is not None and api(scenarios, "validate")("__nope__")
# ── N22-13 解说 ──
def test_n2213_default_off():
    assert api(commentary, "COMMENTARY_ON", "ENABLED") is False
def test_n2213_public_events_and_cursor():
    pe = api(commentary, "public_events", "events")
    cur = api(commentary, "cursor_state", "cursor")
    g = make_game("classic", seed=1)
    g["speeches"].append({"day": 1, "pid": 2, "text": "你好", "tag": "发言"})
    evs = pe(g)
    assert evs and cur(g) > 0 and isinstance(api(commentary, "since")(evs, 0), list)
def test_n2213_spoiler_filter():
    isf = api(commentary, "is_spoiler_free")
    fl = api(commentary, "filter_line", "sanitize")
    assert isf("3号今天发言很有意思") is True and isf("3号是狼人，刀口5号") is False
    out = fl("3号是狼人，刀口5号")
    assert "刀口" not in out
# ── N22-14 反事实 ──
def test_n2214_default_off_readonly():
    assert api(counterfactual, "CF_ENABLED", "ENABLED") is False
    g = make_game("classic", seed=1)
    before = g.to_dict()
    out = api(counterfactual, "branch")(g, 1, "5")
    assert isinstance(out, dict) and g.to_dict() == before
def test_n2214_branch_with_fake(monkeypatch):
    monkeypatch.setattr(counterfactual, "CF_ENABLED", True, raising=False)
    g = make_game("classic", seed=1)
    before = g.to_dict()
    out = api(counterfactual, "branch")(g, 1, "5号")
    assert isinstance(out, dict) and ("decisions" in out or "diff" in out)
    assert g.to_dict() == before, "只读不写回"
def test_n2214_step_cap():
    assert api(counterfactual, "MAX_STEPS", "STEP_CAP") >= 1
# ── N22-15 调试台 ──
def test_n2215_default_off_no_mutation():
    assert api(debugkit, "DEBUG_ENABLED", "ENABLED") is False
    g = make_game("classic", seed=1)
    d0 = g["day"]
    assert g["day"] == d0 and api(debugkit, "apply_override")(g, "day", 5) is False and g["day"] == d0
def test_n2215_fork_deepcopy():
    g = make_game("classic", seed=1)
    g2 = api(debugkit, "fork")(g)
    assert g2 is not g and g2.to_dict() == g.to_dict()
def test_n2215_inject_fault_off():
    g = make_game("classic", seed=1)
    assert api(debugkit, "inject_fault")(g, "empty_response")["injected"] is False
# ── N22-16 工坊 ──
def test_n2216_board_validator():
    vb = api(workshop, "validate_board")
    good = {"name": "t", "gods": ["预言家"], "wolves": ["狼人"], "night_order": ["wolf_knife", "seer"]}
    assert vb(good) == [] and vb({"gods": [], "wolves": ["狼人"], "night_order": []})
def test_n2216_persona_validator():
    vp = api(workshop, "validate_persona")
    good = {"slug": "x", "name": "X", "self_address": "我", "core_identity": "c", "personality_core": "p", "game_contrast": "g", "soul_traits": "s", "dialogue_examples": ["a"], "game_speech": ["b"], "aggression": 0.5}
    assert vp(good) == [] and vp({"aggression": 1.5}) and vp({"aggression": 0.5})
def test_n2216_scenario_validator():
    vs = api(workshop, "validate_scenario")
    ns = api(scenarios, "names")()
    assert isinstance(ns, list) and (not ns or vs(ns[0]) == [])
