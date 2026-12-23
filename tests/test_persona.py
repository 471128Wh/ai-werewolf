# -*- coding: utf-8 -*-
"""D-06：座位断言（HUMAN_SEAT==11、锁定 7、可换 4、候补相位与 4 局轮换）／schema 校验正反边界／
AI 属性守卫（科技词扫描＋三处文本修正）／分层渲染 ≤1200 与社区名守卫／关系网对称校验／
实卡断言（15 张在场且 validate_all 空错／渲染≤1200 无社区名与科技词／座位 slug 全有卡／state 接线 slug）。
v22.0-snap-007：Z-52 重验——评测模式 11 号候补用例 game_no=3 算得 primary（断言写反），改 game_no=1；
＋Z-13 render_block guard 永不被切；＋S22-01 CardStore 显式注入；＋X22-03 开场白去重；＋N22-10 人格演化（开关默认关／上限／身份锚）。"""
from engine import persona as P
from config import seating
def test_d06_seat_assertions():
    """座位断言：HUMAN_SEAT==11；锁定 7；可换 4；15 slug；人类座位返回 "human"；（边界）越界抛 ValueError。"""
    import pytest
    assert seating.HUMAN_SEAT == 11
    assert len(seating.LOCKED) == 7 and len(seating.SWAPPABLE) == 4
    assert len(seating.all_slugs()) == 15
    assert seating.seat_persona(11, 0) == "human"
    assert seating.seat_persona(1, 99) == "doujie", "锁定席不随局号变"
    assert seating.seat_persona(11, 1, human_seat=None) == "xiaodou", "评测模式 11 号按候补池（相位 3，game_no=1 → 候补）"
    with pytest.raises(ValueError):
        seating.seat_persona(13, 0)
def test_d06_backup_rotation_each_once_per_4():
    """候补轮换：每局恰好一个候补上场；每 4 局四个候补各上场一次（正例）；（反例）相位偏移则不成立。"""
    for game_no in range(4):
        ups = [seating.seat_persona(s, game_no) for s in seating.SWAPPABLE]
        backups = {pair[1] for pair in seating.SWAPPABLE.values()}
        assert sum(u in backups for u in ups) == 1, f"第 {game_no} 局应恰好一个候补上场"
    seen = {seating.seat_persona(s, n) for n in range(4) for s in seating.SWAPPABLE}
    assert {pair[1] for pair in seating.SWAPPABLE.values()} <= seen, "四个候补 4 局内各上场一次"
    assert not all(seating.seat_persona(2, n) == "maimai" for n in range(4)), "相位偏移反例：2 号不可能局局麦麦"
def _card(slug="xiaofeiyu"):
    return {"slug": slug, "name": "小肥鱼", "self_address": "本鲸／我", "core_identity": "住家女佣的妹妹", "personality_core": "活泼懒散", "game_contrast": "游戏里直觉流", "soul_traits": "贪吃但重情", "dialogue_examples": ["我是好人啦"], "game_speech": ["懒得想"]}
def test_d06_schema_positive_negative_boundary():
    """schema：合格卡零错（正例）；缺必需/未知字段/枚举外报错（反例）；可选字段可省（边界）。"""
    errs = P.validate_card(_card())
    assert errs == [], errs
    bad = _card()
    bad.pop("soul_traits")
    bad["unknown_field"] = 1
    bad["wolf_style"] = "乱跳"
    errs = P.validate_card(bad)
    assert any("缺必需字段 soul_traits" in e for e in errs)
    assert any("未知字段" in e for e in errs)
    assert any("不在枚举" in e for e in errs)
    assert P.validate_card(_card(), {"required": ["slug"], "properties": {"slug": {"type": "string"}}}) == []
def test_d06_tech_guard_and_text_fixes():
    """AI 属性守卫：科技词扫描命中（正例）；三处文本修正后不再命中（反例）；修正只作用于对应人设（边界）。"""
    assert P.scan_tech("我算力不够") == ["算力"]
    fixed = P._apply_fixes("xiaofeiyu", {"core_identity": "算力不够", "items": ["算力不够"]})
    assert fixed == {"core_identity": "脑子转不过来", "items": ["脑子转不过来"]}
    xou = P._apply_fixes("xiaou", {"a": "在 AI 娘中常处于管事地位", "b": "那是为了性能"})
    assert xou == {"a": "在众人中常处于管事地位", "b": "那是为了效率"}
    assert P._apply_fixes("xiaoke", {"a": "算力不够"}) == {"a": "算力不够"}, "其他人设不套用修正"
def test_d06_render_cap_and_community_guard():
    """分层渲染：≤1200（正例·长卡截断）；铁律句在场（正例）；社区名不自动注入（反例——仅校验层报错）；无卡人类返回空（边界）。"""
    card = _card()
    card["community_names"] = ["鲸鱼娘"]
    card["core_identity"] = "身" * 900
    rels = {"relations": [{"from": "dafeiyu", "to": "xiaofeiyu", "kind": "姐妹", "protect": 0.8, "coop": 0.6, "rivalry": 0.0}]}
    txt = P.render_block(card, P.relation_lines(rels, "xiaofeiyu"))
    assert len(txt) <= P.CAP and "绝不体现任何 AI 或科技属性" in txt
    assert "鲸鱼娘" not in txt, "社区名不得自动进渲染"
    assert "dafeiyu对你：姐妹" in txt
    assert P.render_block({}) != ""  # 空卡仍出铁律句（不抛）
def test_z13_guard_never_chopped():
    """Z-13（正例）：超长卡（身份 1500 字＋两条长示例）渲染 ≤1200 且铁律句完整在末尾；（边界）恰好不超预算时原样保留。"""
    card = _card()
    card["core_identity"] = "身" * 1500
    card["personality_core"] = "静" * 300
    card["dialogue_examples"] = ["例" * 200, "例" * 200]
    guard = "\n【铁律】绝不体现任何 AI 或科技属性；社区名与外号不得出现在发言中。"
    txt = P.render_block(card)
    assert len(txt) <= P.CAP and txt.endswith(guard), "guard 必须完整在末尾"
    short = P.render_block(_card())
    assert short.endswith(guard) and len(short) < P.CAP
def test_d06_relationship_symmetry():
    """关系网：成对声明通过（正例）；单向声明报"不对称"（反例）；数值越界报错（边界）；human 端点允许单向。"""
    ok = {"relations": [{"from": "a", "to": "b", "kind": "x", "protect": 0.5, "coop": 0.5, "rivalry": 0.5}, {"from": "b", "to": "a", "kind": "x", "protect": 0.1, "coop": 0.1, "rivalry": 0.1}, {"from": "a", "to": "human", "kind": "对手", "protect": 0, "coop": 0.2, "rivalry": 0.9}]}
    assert P.validate_relationships(ok, {"a", "b"}) == []
    one = {"relations": [{"from": "a", "to": "b", "kind": "x", "protect": 0.5, "coop": 0.5, "rivalry": 0.5}]}
    assert any("不对称" in e for e in P.validate_relationships(one, {"a", "b"}))
    bad = {"relations": [{"from": "a", "to": "human", "kind": "x", "protect": 1.5, "coop": 0, "rivalry": 0}]}
    assert any("不在 [0,1]" in e for e in P.validate_relationships(bad, {"a"}))
def test_d06_loader_without_files():
    """加载器：load_all 返回 dict、缺文件 load_card 返回 {}（不抛）。"""
    assert isinstance(P.load_all(), dict)
    assert P.load_card("nonexistent_slug") == {}
def test_s2201_cardstore_injection():
    """S22-01（E-10）：CardStore 显式注入——set_store 后 load_card 走新仓（缺文件 {}）；clear_cache 不抛；load_all 仍为 dict。"""
    s = P.CardStore()
    P.set_store(s)
    try:
        assert P.store() is s
        assert s.load("nonexistent_slug") == {}
        P.clear_cache()
        assert isinstance(P.load_all(), dict)
    finally:
        P.set_store(P.CardStore())
# ── v21.0 snap-004 包 8（实卡断言；卡 13–15 已到场——15/15）──
def test_d06_fifteen_cards_valid():
    """D-06 静态验收①：15 张在场且 schema/渲染/关系网全部合法（validate_all 空错）。"""
    errs = P.validate_all()
    assert errs == [], errs
def test_d06_real_cards_render_clean():
    """D-06 静态验收②③：每张渲染 ≤1200、不含社区名与科技词（关系行在场）。"""
    cards = P.load_all()
    assert cards, "人设卡目录为空"
    rels = P.load_relationships()
    for slug, card in cards.items():
        txt = P.render_block(card, P.relation_lines(rels, slug))
        assert len(txt) <= P.CAP, f"{slug} 渲染 {len(txt)} > {P.CAP}"
        assert not P.scan_tech(txt), f"{slug} 渲染含科技词"
        for cn in card.get("community_names") or []:
            assert cn not in txt, f"{slug} 社区名 {cn} 泄入渲染"
def test_d06_seating_slugs_have_cards():
    """D-06：座位表 15 个 slug 各有卡（锁定 7＋可换 4×2）。"""
    for slug in sorted(seating.all_slugs()):
        assert P.load_card(slug), f"缺卡 personas/{slug}.yaml"
def test_d06_state_wires_slug_and_fallback():
    """D-06 接线：new_game 给 AI 座位装 slug（有卡＝全字段卡；无卡＝config 条目兜底且 name 正确）；人类座位 None。"""
    from util import make_game
    g = make_game(seed=1, human_seat=11)  # Z-52 同类：默认人类座位 11（util.make_game 默认评测模式）
    assert g.personas[11] is None, "默认人类 11 号无人设"
    assert g.personas[1]["slug"] == "doujie" and g.personas[1]["name"] == "豆姐"
    assert g.personas[3]["slug"] in ("qianwen", "xiaoqi") and g.personas[3]["name"] == seating.NAME_OF[g.personas[3]["slug"]]
    assert g.personas[7]["slug"] == "dafeiyu"
    assert all((g.personas[s] or {}).get("slug") or s == 11 for s in range(1, 13))
# ── v22.0-snap-007（X22-03 开场白去重／N22-10 人格演化）──
def test_x2203_dedupe_openers_exact_and_near():
    """（正例）完全相同与相似度 ≥0.9 的后到条目删除、首见键保留；（反例）不同条目全部保留；（边界）空串丢弃、空 dict 返回 {}。"""
    from agents import persona as AP
    out = AP.dedupe_openers({"a": "都别绕，直接说结论。", "b": "都别绕，直接说结论。", "c": "都别绕，直接说结论", "d": "完全不同的一句话", "": ""})
    assert set(out) == {"a", "d"} and out["a"] == "都别绕，直接说结论。"
    two = AP.dedupe_openers({"x": "这局我请各位听我说完。", "y": "我极其确定一件事：谁急着定性，谁心虚。"})
    assert set(two) == {"x", "y"}
    assert AP.dedupe_openers({}) == {}
def test_x2203_few_shot_prefers_library_card_fallback():
    """（正例）few_shot 优先开场白库条目；（反例）无库条目回卡 opening_example；（边界）已发言 → None。"""
    from agents import persona as AP
    AP.reset_openers()
    try:
        lib = AP.load_openers()
        if lib:
            slug, text = next(iter(lib.items()))
            fs = AP.few_shot({"slug": slug, "opening_example": "卡里的"}, False)
            assert text in fs
        fs2 = AP.few_shot({"slug": "no-such-slug", "opening_example": "卡里的"}, False)
        assert "卡里的" in fs2
        assert AP.few_shot({"slug": "x", "opening_example": "卡里的"}, True) is None
    finally:
        AP.reset_openers()
def test_n2210_evolution_delta_cap_and_identity_anchor():
    """（正例）delta 上限 EVOLUTION_CAP 且只改 aggression；（反例）身份锚字段永不被改；（边界）无复盘数据 → []。"""
    from agents import persona as AP
    from util import make_game
    g = make_game()
    p = g.players[0]
    g.personas[p.id] = dict(g.personas[p.id], aggression=0.5, core_identity="身份锚")
    log = AP.evolution_log(g, p, {"ok": True, "peer_dims": {p.id: {"speech": 40.0, "lead": 80.0}}})
    assert log and abs(log[0]["aggression"]) == AP.EVOLUTION_CAP and log[0]["aggression"] < 0
    log2 = AP.evolution_log(g, p, {"ok": True, "peer_dims": {p.id: {"speech": 90.0, "lead": 30.0}}})
    assert log2[0]["aggression"] == AP.EVOLUTION_CAP, "带队短板→aggression 上调"
    card = {"aggression": 0.5, "core_identity": "身份锚", "soul_traits": "魂", "appearance": "貌"}
    out = AP.apply_deltas(card, [{"aggression": 0.05, "core_identity": "被改"}])
    assert out["aggression"] == 0.55 and out["core_identity"] == "身份锚" and out["soul_traits"] == "魂" and out["appearance"] == "貌"
    assert AP.evolution_log(g, p, {"ok": False}) == [] and AP.evolution_log(g, p, None) == []
def test_n2210_record_evolution_default_off_writes_nothing(tmp_path, monkeypatch):
    """（正例）开关默认关：record_evolution 返回 {} 且不落盘；（边界）开关开且有数据 → 写入 evolution.json 并计数。"""
    from agents import persona as AP
    from util import make_game
    g = make_game()
    monkeypatch.setattr(AP, "EVOLUTION_PATH", tmp_path / "evolution.json")
    assert AP.EVOLUTION_ENABLED is False
    assert AP.record_evolution(g, {"ok": True, "peer_dims": {1: {"speech": 40.0}}}) == {}
    assert not (tmp_path / "evolution.json").exists()
    monkeypatch.setattr(AP, "EVOLUTION_ENABLED", True)
    out = AP.record_evolution(g, {"ok": True, "peer_dims": {g.players[0].id: {"speech": 40.0}}})
    assert out.get("recorded", 0) >= 1 and (tmp_path / "evolution.json").exists()
