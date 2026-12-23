# -*- coding: utf-8 -*-
"""夜间结算边界：同守同救死 / 单守单救活 / 毒必死 / 梦游免疫 / 破盾刀 / 反伤 / 连摄。
v1.2：＋C-02 女巫被恐惧仍知刀口；＋A-02 守墓人/机械狼 feared 死分支删除；＋C-03 强制行动解析失败重问一次。
v21.0 收口批 1d-11：1d-04（B-75）两向＋负向 5 例——被恐惧 AI 女巫'救'不得用药／未恐惧人类女巫可用药／
无解药不泄刀口／无刀口不出 None号／学习毒块在女巫分支之外；1d-05（B-62/B-63/P-02 核验）4 例——
_agrees helper 与'我不同意刀5号'不计提案／'不同意…'进反驳轮／'别救''不救''我拒绝救'不救／'不毒X号'不落毒。
v21.0 snap-004（包 14 口径同步）：C-01 夜聊重构后 _collect_wolf_stances 并入 _night_talk——test_b62_agree_helper_and_stance 改经 _night_talk 取站位；
＋_night_talk 轮次核 1 例；＋E-01#3 invalid_targets 写点核 1 例。
v22.0-snap-007（Z-28 声明更正）：night._seer_action 经 _pick_target(retries=2)——test_c03_forced_action_reasks_once 转绿；旧"预期红"声明删除。"""
import config
from util import make_game
from engine import night, ports
from fake_decider import FakeDecider
def _villager(g):
    return next(p for p in g.players if p.role == "村民")
class _SayComm:
    """记录型通道：human_speech 恒回给定原文（1d-04 人类女巫用药用例）。"""
    def __init__(self, answer):
        self.answer = answer
        self.log = []
    def ui_log(self, text, kind="info"):
        self.log.append(str(text))
    def human_speech(self, prompt):
        return self.answer
def test_same_guard_and_save_kills():
    g = make_game()
    v = _villager(g)
    g["day"] = 1
    g["_wolf_knife_prefs"] = [v.id]
    g["guard_target"] = v.id
    g["witch_save_target"] = v.id
    night._resolve(g, None)
    assert v.alive is False
    assert g["guard_blocked"] is True
def test_guard_saves_alone():
    g = make_game()
    v = _villager(g)
    g["day"] = 1
    g["_wolf_knife_prefs"] = [v.id]
    g["guard_target"] = v.id
    night._resolve(g, None)
    assert v.alive is True
def test_witch_save_alone():
    g = make_game()
    v = _villager(g)
    g["day"] = 1
    g["_wolf_knife_prefs"] = [v.id]
    g["witch_save_target"] = v.id
    night._resolve(g, None)
    assert v.alive is True
def test_poison_kills_regardless():
    g = make_game()
    v = _villager(g)
    g["day"] = 2
    g["witch_poison_target"] = v.id
    g["poison_actor"] = 2
    night._resolve(g, None)
    assert v.alive is False
    assert any(d["cause"] == "毒杀" and d["pid"] == v.id for d in g.deaths)
def test_dreamer_immune_to_knife():
    g = make_game()
    v = _villager(g)
    g["day"] = 2
    g["_wolf_knife_prefs"] = [v.id]
    g["dreamer"] = v.id
    night._resolve(g, None)
    assert v.alive is True
def test_double_knife_breaks_shield():
    """破盾刀：同守同救也死。"""
    g = make_game()
    v = _villager(g)
    g["day"] = 2
    g["_wolf_knife_prefs"] = []
    g["knife_second"] = v.id
    g["guard_target"] = v.id
    g["witch_save_target"] = v.id
    night._resolve(g, None)
    assert v.alive is False
    assert any(d["cause"] == "双刀" and d["pid"] == v.id for d in g.deaths)
def test_mech_guard_reflects_poison():
    """学习守护挡毒 → 下毒者反伤出局，被毒者存活。"""
    g = make_game()
    v = _villager(g)
    g["day"] = 2
    g["witch_poison_target"] = v.id
    g["poison_actor"] = next(q.id for q in g.players if q.id != v.id)  # v22.0-snap-007 修订：原硬编码 1 与首个村民撞号
    g["mech_guard_target"] = v.id
    night._resolve(g, None)
    assert v.alive is True
    assert any(d["cause"] == "反伤" and d["pid"] == g["poison_actor"] for d in g.deaths)
def test_dream_twice_kills():
    g = make_game()
    v = _villager(g)
    g["day"] = 3
    g["dream_twice"] = True
    g["dreamer"] = v.id
    night._resolve(g, None)
    assert v.alive is False
    assert any(d["cause"] == "梦游二次" for d in g.deaths)
def test_poison_dreamer_immune():
    g = make_game()
    v = _villager(g)
    g["day"] = 2
    g["witch_poison_target"] = v.id
    g["poison_actor"] = 1
    g["dreamer"] = v.id
    night._resolve(g, None)
    assert v.alive is True
def test_c02_witch_feared_still_knows_knife():
    """C-02（封板读法 A）：被恐惧仍知刀口——night_log'刀口告知'；用药仍被阻断。"""
    g = make_game()
    witch = next(p for p in g.players if p.role == "女巫")
    v = _villager(g)
    g["day"] = 2
    g["_wolf_knife_prefs"] = [v.id]
    g["feared_tonight"] = witch.id
    night._witch_action(g, None)
    assert any(e["kind"] == "刀口告知" and e["target"] == v.id for e in g["night_log"]), \
        "被恐惧夜必须仍知刀口（有解药时）"
    assert g["witch_save_target"] is None, "被恐惧当夜仍不可用药"
def test_a02_gravekeeper_feared_dead_branch_removed():
    """A-02（G-10/Q-1）：守墓人与梦魇不同板——feared 死分支已删，不阻断验尸。"""
    g = make_game("gargoyle")
    gk = next(p for p in g.players if p.role == "守墓人")
    g["day"] = 1
    g["feared_tonight"] = gk.id
    night._gravekeeper_action(g, None)
    assert any(e["kind"] == "守墓" for e in g["night_log"])
def test_a02_mech_medium_feared_dead_branch_removed():
    """A-02：机械狼（学习查验）与梦魇不同板——feared 死分支已删。"""
    g = make_game("mech")
    mech = next(p for p in g.players if p.role == "机械狼")
    g["mech_learned"] = "通灵师"
    g["mech_learn_night"] = 1
    g["day"] = 2
    g["feared_tonight"] = mech.id
    ports.get().night["medium"] = 3
    night._medium_action(g, None)
    assert any(e["kind"] == "学习验" for e in g["night_log"])
def test_c03_forced_action_reasks_once():
    """C-03（F-07）：强制行动解析失败重问一次——不再静默跳过（v22：night 经 _pick_target(retries=2)，本例绿）。"""
    class SeqDecider(FakeDecider):
        def __init__(self):
            super().__init__()
            self.calls = 0
        def ai_decide(self, g, p, phase, extra_task="", temperature=None, max_tokens=None):
            if phase == "seer":
                self.calls += 1
                return {"content": "99号" if self.calls == 1 else f"{self.tgt}号"}
            return super().ai_decide(g, p, phase, extra_task, temperature, max_tokens)
    seq = SeqDecider()
    g = make_game()
    seer = next(p for p in g.players if p.role == "预言家")
    seq.tgt = next(q.id for q in g.players if q.alive and q.id != seer.id)
    ports.install_fake(seq)
    night._seer_action(g, None)
    assert seq.calls == 2, "第一次非法必须重问"
    assert any(e["kind"] == "验" and e["target"] == seq.tgt for e in g["night_log"])
# ── v21.0 收口批 1d-11（1d-04·B-75 两向＋负向）──
def test_b75_feared_ai_witch_cannot_use():
    """1d-04 正例：被恐惧的 AI 女巫回'救'——不进用药流程、解药不减、刀口告知写入。"""
    g = make_game()
    witch = next(p for p in g.players if p.role == "女巫")
    v = _villager(g)
    g["day"] = 2
    g["_wolf_knife_prefs"] = [v.id]
    g["feared_tonight"] = witch.id
    ports.get().raw["witch"] = "救"
    night._witch_action(g, None)
    assert g["witch_save_target"] is None
    assert witch.flags["antidote"] == 1
    assert any(e["kind"] == "刀口告知" and e["target"] == v.id for e in g["night_log"])
def test_b75_unfeared_human_witch_can_use():
    """1d-04 反例：未恐惧的人类女巫回'救'——落救、解药消耗。"""
    g0 = make_game(seed=1)
    wid = next(p.id for p in g0.players if p.role == "女巫")
    g = make_game(seed=1, human_seat=wid)  # 同 seed 同角色分布——该座仍为女巫且为人类
    witch = next(p for p in g.players if p.role == "女巫")
    assert witch.human is True
    v = _villager(g)
    g["day"] = 2
    g["_wolf_knife_prefs"] = [v.id]
    night._witch_action(g, _SayComm("救"))
    assert g["witch_save_target"] == v.id and witch.flags["antidote"] == 0
def test_b75_feared_no_antidote_no_leak():
    """1d-04 负例：被恐惧的人类女巫无解药——不泄刀口（日志无'刀口是'、无刀口告知）。"""
    g0 = make_game(seed=1)
    wid = next(p.id for p in g0.players if p.role == "女巫")
    g = make_game(seed=1, human_seat=wid)
    witch = next(p for p in g.players if p.role == "女巫")
    witch.flags["antidote"] = 0
    v = _villager(g)
    g["day"] = 2
    g["_wolf_knife_prefs"] = [v.id]
    g["feared_tonight"] = witch.id
    comm = _SayComm("")
    night._witch_action(g, comm)
    assert not any("刀口是" in t for t in comm.log)
    assert any("无法用药" in t for t in comm.log)
    assert not any(e["kind"] == "刀口告知" for e in g["night_log"])
def test_b75_feared_no_knife_no_none_text():
    """1d-04 边界：空刀夜被恐惧的人类女巫——不出'None号'。"""
    g0 = make_game(seed=1)
    wid = next(p.id for p in g0.players if p.role == "女巫")
    g = make_game(seed=1, human_seat=wid)
    witch = next(p for p in g.players if p.role == "女巫")
    g["day"] = 2
    g["feared_tonight"] = witch.id
    comm = _SayComm("")
    night._witch_action(g, comm)
    assert not any("None" in t for t in comm.log)
    assert any("无法用药" in t for t in comm.log)
def test_b75_mech_poison_outside_witch_branch():
    """1d-04 结构：学习毒药块在女巫 feared 分支之外——人工置 feared（mech 板不可达）仍处理学习毒。"""
    g = make_game("mech")
    mech = next(p for p in g.players if p.role == "机械狼")
    witch = next(p for p in g.players if p.role == "女巫")
    g["mech_learned"] = "女巫"
    g["mech_learn_night"] = 1
    g["day"] = 2
    g["feared_tonight"] = witch.id  # 不可达场景，仅验结构
    tgt = next(q.id for q in g.players if q.alive and q.id != mech.id)
    ports.get().raw["witch"] = f"毒{tgt}"
    night._witch_action(g, None)
    assert g["mech_poison_target"] == tgt
    assert any(e["kind"] == "学习毒" and e["target"] == tgt for e in g["night_log"])
# ── v21.0 收口批 1d-11（1d-05·B-62/B-63/P-02 不毒守卫核验）──
def test_b62_agree_helper_and_stance():
    """B-62：_agrees 四例；'我不同意刀5号'不计提案（snap-004 口径：站位经 _night_talk 采集——_collect_wolf_stances 已并入夜聊循环）。"""
    assert night._agrees("同意刀5号") is True
    assert night._agrees("不同意刀5号") is False
    assert night._agrees("我拒绝同意") is False
    assert night._agrees("反对刀5号") is False
    g = make_game()
    wolf = next(p for p in g.players if p.role == "狼人")
    ports.get().raw["wolf_chat"] = "我不同意刀5号"
    stances = night._night_talk(g, None, [wolf], {}, night._knife_candidates(g))
    assert stances[0][1] is None, "'我不同意刀5号'不得计为刀 5 号提案"
def test_b62_disagree_becomes_objection():
    """B-62：反驳轮过滤——'不同意刀X号'进入反驳轮（基线把它当同意排除）。"""
    g = make_game()
    wolves = [p for p in g.players if p.role == "狼人"][:2]
    goods = night._knife_candidates(g)
    seq = {wolves[0].id: f"刀{goods[0]}号|理由", wolves[1].id: f"不同意刀{goods[0]}号|理由"}
    class TwoDecider(FakeDecider):
        def ai_decide(self, g_, p_, phase, extra_task="", temperature=None, max_tokens=None):
            if phase == "wolf_chat":
                return {"content": seq.get(p_.id, "同意|理由")}
            return super().ai_decide(g_, p_, phase, extra_task, temperature, max_tokens)
    ports.install_fake(TwoDecider())
    g["day"] = 1
    proposal = night._wolf_round(g, None)
    assert proposal == goods[0]
    assert any("（反对刀" in e["text"] for e in g["wolf_channel"]), "不同意者应进入反驳轮"
def test_b63_save_negation():
    """B-63：'别救''不救''我拒绝救'不落救（正例×3）；'救'落救（反例）。"""
    for raw, expect in (("别救", None), ("不救", None), ("我拒绝救", None), ("救", "ok")):
        g = make_game()
        witch = next(p for p in g.players if p.role == "女巫")
        v = _villager(g)
        g["day"] = 2
        g["_wolf_knife_prefs"] = [v.id]
        ports.get().raw["witch"] = raw
        night._witch_action(g, None)
        if expect is None:
            assert g["witch_save_target"] is None and witch.flags["antidote"] == 1, raw
        else:
            assert g["witch_save_target"] == v.id, raw
def test_p02_poison_negation_verified():
    """P-02 守卫核验（1d-05）：'不毒X号''我拒绝毒X号'不落毒（正例×2）；'毒X号'落毒（反例）。"""
    for raw, expect in (("不毒", None), ("我拒绝毒", None), ("毒", "ok")):
        g = make_game()
        witch = next(p for p in g.players if p.role == "女巫")
        v = _villager(g)
        g["day"] = 2
        ports.get().raw["witch"] = raw + str(v.id)
        night._witch_action(g, None)
        if expect is None:
            assert g["witch_poison_target"] is None and witch.flags["poison"] == 1, raw
        else:
            assert g["witch_poison_target"] == v.id, raw
# ── v21.0 snap-004（C-01 口径核／E-01#3 写点核）──
def test_c01_night_talk_three_rounds_in_channel():
    """C-01 口径核：_night_talk 默认 TALK_ROUNDS 轮，每轮每狼一条 wolf_channel（带 round）；末轮立场为准。"""
    g = make_game()
    wolves = [p for p in g.players if p.role in config.WOLF_TEAM_ROLES]
    goods = night._knife_candidates(g)
    ports.get().raw["wolf_chat"] = f"刀{goods[0]}号|画像"
    stances = night._night_talk(g, None, wolves, {}, goods)
    assert len(g["wolf_channel"]) == night.TALK_ROUNDS * len(wolves)
    assert sorted({e["round"] for e in g["wolf_channel"]}) == list(range(1, night.TALK_ROUNDS + 1))
    assert all(t == goods[0] for _, t, _ in stances)
def test_e01_invalid_targets_counted_at_pick_target():
    """E-01#3 写点核（正例）：_pick_target 解析失败一次 → eval_meta.invalid_targets[pid]=1 且记 schema_reject 事件（A-05）；
    （反例）合法目标不计数。"""
    g = make_game()
    seer = next(p for p in g.players if p.role == "预言家")
    goods = [q.id for q in g.players if q.alive and q.id != seer.id]
    ports.get().raw["seer"] = "99号"
    assert night._pick_target(g, None, seer, "seer", goods, "选择", retries=1) is None
    assert g["eval_meta"]["invalid_targets"][seer.id] == 1
    assert any(e.get("kind") == "schema_reject" for e in g["eval_meta"]["events"])
    ports.get().raw["seer"] = f"{goods[0]}号"
    assert night._pick_target(g, None, seer, "seer", goods, "选择", retries=1) == goods[0]
    assert g["eval_meta"]["invalid_targets"][seer.id] == 1


# ── v22.1 大改批5：金丝雀补杀（存活变异→必杀测试）──
def test_witch_cannot_self_save():
    """封板判定1（P1-8）：刀口是女巫本人时，就算说"救"也不自救——解药不耗、无救记录。金丝雀补杀：女巫可自救。"""
    g = make_game()
    w = next(p for p in g.players if p.role == "女巫")
    class _Save(FakeDecider):
        def ai_decide(self, g_, p_, phase, extra_task="", temperature=None, max_tokens=None):
            return {"content": "救"} if phase == "witch" else super().ai_decide(g_, p_, phase, extra_task, temperature, max_tokens)
    ports.install_fake(_Save())
    night._witch_potion(g, None, w, w.id, True, True, True)
    assert w.flags["antidote"] == 1 and g["witch_used"]["antidote"] is False, "自救被放行：解药已耗"
    assert not any(e.get("kind") == "救" and e.get("actor") == w.id for e in g["night_log"])


def test_double_knife_breaks_guard():
    """机械狼双刀破盾：第二刀无视守卫/解药，目标必死（cause 双刀）。金丝雀补杀：破盾刀失效。"""
    g = make_game(); v = _villager(g)
    g["day"] = 2; g["guard_target"] = v.id; g["knife_second"] = v.id
    night._resolve(g, None)
    assert v.alive is False and any(d["cause"] == "双刀" and d["pid"] == v.id for d in g.deaths), "双刀被守卫挡住"


def test_last_wolf_fallback_delegation(monkeypatch):
    """小狼全灭时狼队协商必须交给 _last_wolf_knife 补位（机械狼/石像鬼独立接刀，封板 R-79）。金丝雀补杀：最后一狼无人接刀。"""
    import config
    from engine import wolf_talk
    g = make_game()
    for p in g.players:
        if p.role in config.WOLF_TEAM_ROLES: p.alive = False
    called = []
    monkeypatch.setattr(wolf_talk, "_last_wolf_knife", lambda g_, c_: called.append(1) or 7)
    assert night._wolf_round(g, None) == 7 and called == [1], "无人接刀时未走补位"
