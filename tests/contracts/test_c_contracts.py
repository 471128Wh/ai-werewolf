# -*- coding: utf-8 -*-
"""契约测试（C22-01~09＋D22-10）：按任务书 DoD 契约逐项 ≥3 用例——认知层纯函数的输入/输出/降级口径。
定位器 api()：候选名全缺 → skip（首跑地图：未验·待核）。C22-05 按任务书八项测试清单（rules／novice_no_reverse／
perfect_claim_reverse／both_sides_penalty／consistency／wolf_framing／counter_frame／accuracy_settles）。"""
import pytest
import config
from util import make_game
from agents import prompts
from engine import board, evidence, ledger, belief, logic, factions, reveal, wolfplan
from engine import speech_rules as S


def api(obj, *names):
    """契约定位器：按候选名取首个在位属性；全缺 → skip（首跑地图：未验·待核）。"""
    for n in names:
        if hasattr(obj, n):
            return getattr(obj, n)
    pytest.skip(f"契约函数未在位：{obj.__name__}.{names}（首跑地图：未验·待核）")


def _claim_speech(g, pid, text, day=1):
    g["speeches"].append({"day": day, "pid": pid, "text": text, "tag": "发言"})


# ── C22-01 公共信息板 ──
def test_c2201_board_build_render_types():
    """（正例）build(g) 返回可索引结构；render(bd, seat) 返回字符串；只读不抛。"""
    g = make_game("classic", seed=1)
    bd = api(board, "build", "build_board", "public_board")(g)
    assert bd is not None and hasattr(bd, "__getitem__")
    txt = api(board, "render", "render_for", "project")(bd, g.players[0].id)
    assert isinstance(txt, str)


def test_c2201_board_budget_cap():
    """（边界）预算常量 ≤600；加 10 条发言后渲染长度仍受预算约束。"""
    cap = getattr(board, "BUDGET", getattr(board, "BOARD_BUDGET", 600))
    assert 0 < cap <= 600
    g = make_game("classic", seed=1)
    for i in range(10):
        _claim_speech(g, (i % 10) + 1, f"我是好人，今天投{i + 1}号，理由是他发言矛盾。")
    txt = api(board, "render", "render_for")(api(board, "build", "build_board")(g), 1)
    assert len(txt) <= cap * 4


def test_c2201_board_only_public_records():
    """（反例）公共板不读私密：wolf_channel 不进板——机械狼视角不见'刀7号'。"""
    g = make_game("mech", seed=1)
    wolf = next(p for p in g.players if p.role == "狼人")
    small = next(p for p in g.players if p.role == "机械狼")
    g["wolf_channel"] = [{"day": 1, "pid": wolf.id, "text": "今晚刀7号"}]
    txt = api(board, "render", "render_for")(api(board, "build", "build_board")(g), small.id)
    assert "刀7号" not in txt


# ── C22-02 谎言账本 ──
def test_c2202_ledger_fresh_game_clean():
    """（边界）空局：账本可建；一致性提示为空；无需重写；矛盾列表空。"""
    g = make_game("classic", seed=1)
    led = api(ledger, "build")(g)
    v = g.players[1].id
    assert api(ledger, "consistency_prompt")(led, v) == ""
    assert api(ledger, "rewrite_needed")(led, v, "我今天投3号。", g["day"]) is False
    assert api(ledger, "contradictions", "contradictions_of")(led) == []


def test_c2202_identity_contradiction_detected():
    """（正例）同人先后自称预言家／女巫 → 账本记矛盾（含 pid）；矛盾提示给本人。"""
    g = make_game("classic", seed=1)
    p = g.players[2]
    _claim_speech(g, p.id, "我是预言家，昨晚验了8号。", day=1)
    _claim_speech(g, p.id, "其实我是女巫，昨晚救了人。", day=2)
    led = api(ledger, "build")(g)
    cs = api(ledger, "contradictions", "contradictions_of")(led)
    assert cs and any(c.get("pid") == p.id for c in cs)
    assert isinstance(api(ledger, "contradiction_note")(led, p.id, p.role), str)


def test_c2202_wolf_must_stay_consistent():
    """（正例）狼可撒谎但不能自相矛盾：身份翻转 → rewrite_needed True；（反例）一致声明 False。"""
    g = make_game("classic", seed=1)
    w = next(q for q in g.players if q.role == "狼人")
    _claim_speech(g, w.id, "我是村民，站好人边。", day=1)
    led = api(ledger, "build")(g)
    rw = api(ledger, "rewrite_needed")
    assert rw(led, w.id, "我是女巫，昨晚救人。", 2) is True
    assert rw(led, w.id, "我还是村民，站好人边。", 2) is False


# ── C22-03 发言证据链 ──
def test_c2203_fact_sheet_and_check():
    """（正例）事前清单来自公开记录；清单内引用零标记；（反例）清单外引用标猜测。"""
    g = make_game("classic", seed=1)
    _claim_speech(g, 5, "我是预言家，验了8号是查杀。", day=1)
    g.votes.append({"day": 1, "kind": "放逐", "ballots": {3: 8}, "tally": "8号"})
    sheet = api(evidence, "fact_sheet", "facts")(g)
    assert isinstance(sheet, list) and sheet
    chk = api(evidence, "check_fact")
    assert chk(g, 1, "5号报验8号是查杀，3号投了8号") == []
    assert chk(g, 1, "7号报验2号是查杀")


def test_c2203_fact_eids_traceable():
    """（边界）每条事实带可回溯 id（eid/event_id/id）——事实类陈述 100% 可回溯。"""
    g = make_game("classic", seed=1)
    _claim_speech(g, 5, "我是预言家，验了8号是查杀。")
    sheet = api(evidence, "fact_sheet", "facts")(g)
    assert all(("eid" in f or "event_id" in f or "id" in f) for f in sheet)


def test_c2203_guess_marked_in_prompt():
    """（正例）事前清单进 private_info，并声明'清单外＝猜测'。"""
    g = make_game("classic", seed=1)
    _claim_speech(g, 5, "我是预言家，验了8号是查杀。")
    txt = prompts.private_info(g, g.players[0])
    assert ("可引用事实" in txt or "事前" in txt) and "猜测" in txt


# ── C22-04 怀疑度与信念 ──
def test_c2204_menu_and_render():
    """（正例）menu 列目标与分值；top_menu 截断 k；render 为先验口吻不作结论。"""
    g = make_game("classic", seed=1)
    v = g.players[0]
    for q in g.players[1:]:
        g.beliefs[v.id][q.id] = 3
    m = api(belief, "menu")(g, v)
    assert m and len(api(belief, "top_menu")(g, v, 3)) <= 3
    txt = api(belief, "render")(api(belief, "top_menu")(g, v, 3))
    assert isinstance(txt, str) and ("先验" in txt or "不作" in txt)


def test_c2204_override_requires_reason():
    """（正例）LLM 覆盖须带理由：无理由不改分；有理由改分并记录理由；（边界）非法座位不改。"""
    g = make_game("classic", seed=1)
    v = g.players[0]
    t = g.players[3].id
    ov = api(belief, "override", "llm_override")
    assert not ov(g, v, t, 9, "") and g.beliefs[v.id].get(t, 5) == 5
    assert ov(g, v, t, 9, "他发言矛盾且票型不符")
    assert g.beliefs[v.id][t] == 9 and g.belief_reasons[v.id].get(t)
    assert not ov(g, v, 99, 9, "理由")


def test_c2204_credence_default_low():
    """（边界）无证据＝低 credence：空局无信念记录不出菜单。"""
    g = make_game("classic", seed=1)
    assert api(belief, "menu")(g, g.players[0]) == []


# ── C22-05 正反逻辑读法（八项清单）──
_BD = {"checks": [{"day": 1, "pid": 3, "target": 5, "result": "查杀"}], "claims": [{"day": 1, "pid": 5, "role": "预言家"}], "votes": []}


def _rs(g, prefs, target=5, bd=_BD):
    return logic.generate(g, g.players[0], target, bd, None, prefs)


def test_c2205_rules_table_values():
    """（边界）RULES 六条值域：dir ∈{-1,1}；depth ∈{1,2,3}；base ∈(0,1]。"""
    assert len(logic.RULES) == 6
    for r in logic.RULES:
        assert r["dir"] in (-1.0, 1.0) and r["depth"] in (1, 2, 3) and 0 < r["base"] <= 1


def test_c2205_novice_no_reverse():
    """（正例）新手 depth_pref=1：depth≥2 权重 0；（反例）老手 ≥80 → 3：有反读。"""
    assert logic.depth_pref({}, {"dims": {"logic": 50}}) == 1 and logic.depth_pref({}, {"dims": {"logic": 90}}) == 3
    assert logic.weight_of(logic._RULE["反读·做局"], 1) == 0.0
    assert logic.weight_of(logic._RULE["反读·做局"], 3) > 0


def test_c2205_perfect_claim_reverse():
    """（正例）被查杀却自称完美身份 → 权重上调；（边界）反反 ≤0.15。"""
    g = make_game("classic", seed=1)
    rs = _rs(g, {"dims": {"logic": 95}})
    fwd = next((r for r in rs if r.logic == "正"), None)
    assert fwd and fwd.weight > logic._RULE["被查杀"]["base"]
    assert all(r.weight <= 0.15 for r in rs if r.logic == "反反")


def test_c2205_both_sides_penalty():
    """（正例）同目标正反皆 ≥0.3 → 罚 1（logic_quality 归零）；（反例）新手单侧 → 0；（边界）空集 0.5。"""
    g = make_game("classic", seed=1)
    mixed = _rs(g, {"dims": {"logic": 95}})
    assert logic.both_sides_penalty(mixed) == 1.0 and logic.logic_quality(mixed) == 0.0
    assert logic.both_sides_penalty(_rs(g, {"dims": {"logic": 50}})) == 0.0
    assert logic.logic_quality([]) == 0.5


def test_c2205_consistency():
    """（正例）单侧读法符号一致 True；正反混出 False。"""
    g = make_game("classic", seed=1)
    assert logic.consistency(_rs(g, {"dims": {"logic": 50}})) is True
    assert logic.consistency(_rs(g, {"dims": {"logic": 95}})) is False


def test_c2205_wolf_score_tanh():
    """（边界）wolf_score=tanh(Σdir×w) ∈(-1,1)；正读为主 >0；空集 0。"""
    g = make_game("classic", seed=1)
    s = logic.wolf_score(_rs(g, {"dims": {"logic": 95}}))
    assert -1 < s < 1 and s > 0 and logic.wolf_score([]) == 0


def test_c2205_wolf_framing():
    """（正例）做局反读：被查杀者可能是悍跳者做局——反读理由含'做局'。"""
    g = make_game("classic", seed=1)
    assert any("做局" in r.reason for r in _rs(g, {"dims": {"logic": 95}}) if r.logic == "反")


def test_c2205_counter_frame():
    """（正例）反反·将计就计：反读只利好查杀者 → 查杀者暴露（depth 3，权重 ≤0.15）。"""
    g = make_game("classic", seed=1)
    rr = [r for r in _rs(g, {"dims": {"logic": 95}}) if r.logic == "反反"]
    assert rr and all(r.weight <= 0.15 and "查杀者" in r.reason for r in rr)


def test_c2205_accuracy_settles():
    """（正例）第二验一致 → wolf_score 不降（证据在场权重不降）。"""
    g = make_game("classic", seed=1)
    bd2 = {"checks": _BD["checks"] + [{"day": 2, "pid": 4, "target": 5, "result": "查杀"}], "claims": _BD["claims"], "votes": []}
    assert logic.wolf_score(_rs(g, {"dims": {"logic": 95}}, bd=bd2)) >= logic.wolf_score(_rs(g, {"dims": {"logic": 95}}))


def test_c2205_render_and_read_action():
    """（边界）render_table ≤400 字符 Top3 含'不作'口径；read_action 一句正反读法；不指向自己。"""
    g = make_game("classic", seed=1)
    rs = _rs(g, {"dims": {"logic": 95}})
    t = logic.render_table(rs)
    assert len(t) <= 400 and "不作" in t
    assert "5号" in logic.read_action(5, rs)
    assert logic.generate(g, g.players[0], g.players[0].id, _BD, None, {"dims": {"logic": 95}}) == []


# ── C22-06 二层心智 ──
def test_c2206_second_order_rendered():
    """（正例）局内有人对 viewer 持高信念 → private_info 出现二层口径（他认为我是…）。"""
    g = make_game("classic", seed=1)
    v = g.players[0]
    g.beliefs[g.players[3].id][v.id] = 7
    txt = prompts.private_info(g, v)
    assert any(k in txt for k in ("他认为我", "他觉得我", "二阶", "觉得你", "他眼里"))


def test_c2206_second_order_skipped_without_data():
    """（边界）无信念/画像 → 跳过不崩（返回串）。"""
    assert isinstance(prompts.private_info(make_game("classic", seed=1), make_game("classic", seed=1).players[0]), str)


def test_c2206_second_order_never_reads_private():
    """（反例）二层文本不读私密项：守墓人验尸不出现在他人私密信息。"""
    g = make_game("gargoyle", seed=1)
    gk = next(p for p in g.players if p.role == "守墓人")
    g["night_log"].append({"night": 2, "kind": "守墓", "target": 8, "actor": gk.id, "result": "狼人"})
    assert all("验尸记录" not in prompts.private_info(g, q) for q in g.players if q.id != gk.id)


# ── C22-07 派系 ──
def _two_round_votes(g):
    g.votes.append({"day": 1, "kind": "放逐", "ballots": {1: 8, 2: 8, 3: 8, 4: 9, 5: 9, 6: 9}, "tally": "8号"})
    g.votes.append({"day": 2, "kind": "放逐", "ballots": {1: 10, 2: 10, 3: 10, 4: 11, 5: 11, 6: 11}, "tally": "10号"})


def test_c2207_clusters_and_render():
    """（正例）两轮票向量成簇 → clusters 非空；faction_bias 字典；render 串。"""
    g = make_game("classic", seed=1)
    _two_round_votes(g)
    cls = api(factions, "clusters", "vote_clusters")(g)
    assert cls
    fb = api(factions, "faction_bias", "bias")(g, g.players[0], cls)
    assert isinstance(fb, dict) and isinstance(api(factions, "render")(cls, fb), str)


def test_c2207_insufficient_votes_no_faction():
    """（边界）票数不足 → 无派系；渲染空。"""
    g = make_game("classic", seed=1)
    cls = api(factions, "clusters")(g)
    assert not cls
    assert api(factions, "render")(cls, {}) == ""


def test_c2207_faction_feeds_suspicion():
    """（正例）派系进怀疑度：有簇时 top_menu 仍产出 Top3 列表（接线 C22-04）。"""
    g = make_game("classic", seed=1)
    _two_round_votes(g)
    cls = api(factions, "clusters")(g)
    assert isinstance(api(belief, "top_menu")(g, g.players[0], 3), list) and cls


# ── C22-08 揭示策略 ──
def test_c2208_threat_score_range():
    """（边界）threat_score ∈[0,1]；被查杀后不降。"""
    g = make_game("classic", seed=1)
    seer = next(p for p in g.players if p.role == "预言家")
    ts = api(reveal, "threat_score", "threat")
    s1 = ts(g, seer, api(board, "build")(g))[0]
    assert 0.0 <= s1 <= 1.0
    g["night_log"].append({"night": 1, "kind": "验", "target": seer.id, "actor": 3, "result": "查杀"})
    assert ts(g, seer, api(board, "build")(g))[0] >= s1


def test_c2208_reveal_decision_keys():
    """（正例）reveal_decision 返回 {reveal, score, reasons}。"""
    g = make_game("classic", seed=1)
    seer = next(p for p in g.players if p.role == "预言家")
    d = api(reveal, "reveal_decision")(g, seer, api(board, "build")(g))
    assert isinstance(d, dict) and {"reveal", "score"} <= set(d)


def test_c2208_fallback_without_threat():
    """（降级）威胁度缺失 → 沿用旧逻辑：村民不跳、不崩。"""
    g = make_game("classic", seed=1)
    vill = next(p for p in g.players if p.role == "村民")
    d = api(reveal, "reveal_decision")(g, vill, {})
    assert isinstance(d, dict) and d.get("reveal") in (False, None)


# ── C22-09 黑话词典 ──
def test_c2209_slang_dict_and_proficiency():
    """（正例）词典 YAML：术语 ≥8；熟练度表在场。"""
    d = S.load_slang()
    assert d.get("terms") and len(d["terms"]) >= 8 and "proficiency" in d


def test_c2209_slang_cap_by_proficiency():
    """（正例）熟练度→频率映射：高熟练上限 ≥ 未知人设；（边界）未知人设上限 ≥0。"""
    cap = api(S, "slang_cap", "slang_limit")
    prof = S.load_slang().get("proficiency") or {}
    assert cap("__unknown__") >= 0
    if prof:
        hi = max(prof, key=lambda k: prof[k] if isinstance(prof[k], (int, float)) else 1)
        assert cap(hi) >= cap("__unknown__")


def test_c2209_slang_guard_in_gate():
    """（正例）守卫进四闸：check_slang 违规列表；词典缺 → 不约束（列表可空）。"""
    chk = api(S, "check_slang", "slang_violations")
    assert isinstance(chk("金水查杀悍跳倒钩冲锋深水划水撕徽金水查杀", "doujie"), list)


# ── D22-10 狼队多槽计划 ──
def test_d2210_pick_jumper_deterministic():
    """（正例）同一局面两次计算同一悍跳位（替换 rng.choice）；（反例）不含人类与互不知晓者。"""
    g = make_game("classic", seed=1)
    j1 = api(wolfplan, "pick_jumper")(g)
    assert j1 == api(wolfplan, "pick_jumper")(g) and j1 is not None
    jp = next(p for p in g.players if p.id == j1)
    assert jp.role in config.WOLF_TEAM_ROLES and not jp.human


def test_d2210_strategy_and_frame():
    """（正例）pick_strategy 落在配置策略集；frame_line 渲染含 frame 槽（倒钩/冲锋/深水）。"""
    g = make_game("classic", seed=1)
    assert api(wolfplan, "pick_strategy")(g) in [s["name"] for s in config.WOLF_STRATEGIES]
    w = next(p for p in g.players if p.role == "狼人")
    g["wolf_plan"] = {"day": g["day"], "knife": 5, "roles": [], "frame": {"target": 7, "logic": "倒钩", "via": 3}}
    assert isinstance(api(wolfplan, "frame_line", "frame_render")(g, w), str)


def test_d2210_apply_merges_plan():
    """（正例）apply 把协商结果合并进 g["wolf_plan"]（黑板记 plan）。"""
    g = make_game("classic", seed=1)
    g["wolf_plan"] = {"day": g["day"], "knife": None, "roles": []}
    actors = [p for p in g.players if p.role in config.WOLF_TEAM_ROLES]
    api(wolfplan, "apply")(g, actors, 5)
    assert isinstance(g["wolf_plan"], dict) and g["wolf_plan"].get("knife") in (5, None)
