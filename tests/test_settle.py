# -*- coding: utf-8 -*-
"""结算链：抑制白名单 / 胜负先于技能 / 首夜遗言制 / N-7 天亮枪伤免疫 / C-07 同事件重复投递幂等 / F-12 枪口裸号可解析。
v21.0 收口批 1d-11：P-06（B-37）免疫日志 .human 门控两向＋白天不适用边界；P-02 枪口否定（'不开枪X号''我拒绝开枪X号'→压枪）。"""
import config
from util import make_game
from engine import settle
def _role(g, role):
    return next((p for p in g.players if p.role == role), None)
class _RecComm:
    """记录型通道（P-06 免疫日志断言用）。"""
    def __init__(self):
        self.log = []
    def ui_log(self, text, kind="info"):
        self.log.append(str(text))
    def human_speech(self, prompt):
        return ""
def test_whitelist_from_config():
    assert "夜刀" in config.GUN_OK_CAUSES and "放逐" in config.GUN_OK_CAUSES
    assert "毒杀" not in config.GUN_OK_CAUSES  # 抑制是例外：名单外一律不许枪
    assert "双刀" not in config.GUN_OK_CAUSES  # 双刀在 settle 里显式视同狼刀
def test_poison_suppresses_gun():
    g = make_game()
    h = _role(g, "猎人")
    g["day"] = 2
    h.alive = False
    g.deaths.append({"day": 2, "pid": h.id, "cause": "毒杀", "role": "猎人"})
    settle.settle_chain(g, None, [{"pid": h.id, "cause": "毒杀", "lw": False}], scene="dawn")
    assert not any(d["cause"] == "枪杀" for d in g.deaths)
def test_duel_suppresses_wolf_king_take():
    """决斗死因不放枪（合成死因单元断言——8 板中被决斗的狼王不可达，见 ARCHITECTURE §5 注记）。"""
    g = make_game("wolf_king")
    wk = _role(g, "狼王")
    g["day"] = 2
    wk.alive = False
    g.deaths.append({"day": 2, "pid": wk.id, "cause": "决斗", "role": "狼王"})
    settle.settle_chain(g, None, [{"pid": wk.id, "cause": "决斗", "lw": False}], scene="dawn")
    assert not any(d["cause"] == "枪杀" for d in g.deaths)
def test_first_night_lw_only():
    g = make_game()
    v = next(p for p in g.players if p.role == "村民")
    v.alive = False
    g.deaths.append({"day": 1, "pid": v.id, "cause": "夜刀", "role": v.role})
    settle.settle_chain(g, None, [{"pid": v.id, "cause": "夜刀", "lw": True}], scene="dawn")
    assert any(s["pid"] == v.id and s["tag"] == "遗言" for s in g["speeches"])
    g2 = make_game(seed=2)
    v2 = next(p for p in g2.players if p.role == "村民")
    v2.alive = False
    g2.deaths.append({"day": 2, "pid": v2.id, "cause": "夜刀", "role": v2.role})
    settle.settle_chain(g2, None, [{"pid": v2.id, "cause": "夜刀", "lw": False}], scene="dawn")
    assert not any(s["pid"] == v2.id and s["tag"] == "遗言" for s in g2["speeches"])
def test_dawn_emotion_on_night_deaths():
    """夜死者在 dawn 场景触发 on_night_deaths。"""
    g = make_game("mech")
    regular = next(p for p in g.players if p.role == "狼人")
    other = [p for p in g.players if p.role == "狼人" and p.id != regular.id][0]
    regular.alive = False
    g.deaths.append({"day": 1, "pid": regular.id, "cause": "夜刀", "role": "狼人"})
    settle.settle_chain(g, None, [{"pid": regular.id, "cause": "夜刀", "lw": True}], scene="dawn")
    assert g["emotions"][other.id]["mood"] == "焦虑"
def test_gun_wound_immune_at_dawn_only():
    """N-7（硬约束④）：天亮链（夜间归属）枪伤查梦游者免疫；白天枪伤不适用。"""
    g = make_game()
    v = next(p for p in g.players if p.role == "村民")
    assert settle._immune(g, v, "枪杀", "dawn") is False  # 非梦游者
    g["dreamer"] = v.id
    assert settle._immune(g, v, "枪杀", "dawn") is True  # 梦游者免疫夜间归属枪伤
    assert settle._immune(g, v, "枪杀", "exile") is False  # 白天枪伤不适用
def test_c07_same_event_delivered_twice_settles_once():
    """C-07：同 (pid, cause) 重复投递幂等——只落地一次、只一次遗言。"""
    g = make_game()
    v = next(p for p in g.players if p.role == "村民")
    v.alive = False
    g.deaths.append({"day": 1, "pid": v.id, "cause": "夜刀", "role": v.role})
    ev = {"pid": v.id, "cause": "夜刀", "lw": True}
    settled = settle.settle_chain(g, None, [ev, dict(ev)], scene="dawn")
    assert len(settled) == 1
    assert sum(1 for s in g["speeches"] if s["pid"] == v.id and s["tag"] == "遗言") == 1
def test_f12_gun_bare_number_parsed(fake_env):
    """F-12：归一化/原文裸号（如 "5"）必须能解析为枪口——原正则要求"X号"致静默压枪。"""
    g = make_game()
    h = _role(g, "猎人")
    g["day"] = 2
    h.alive = False
    alive_ids = [q.id for q in g.players if q.alive]
    fake_env.raw["gun"] = str(alive_ids[0])
    assert settle.decide_gun_target(g, None, h) == alive_ids[0]
# ── v21.0 收口批 1d-11（P-06 免疫日志门控／P-02 枪口否定）──
def test_p06_immune_log_gated():
    """P-06（B-37）：免疫日志 .human 门控——AI 梦游者不见'免疫'（正例）；人类梦游者见（反例）；白天枪伤不适用免疫（边界）。"""
    g = make_game("dream")
    v = next(p for p in g.players if p.role == "村民")
    g["dreamer"] = v.id
    comm = _RecComm()
    settle.settle_chain(g, comm, [{"pid": v.id, "cause": "夜刀", "lw": True}], scene="dawn")
    assert v.alive is True
    assert not any("免疫" in t for t in comm.log), "AI 梦游者不得看到免疫日志"
    g0 = make_game("dream", seed=1)
    vid = next(p.id for p in g0.players if p.role == "村民")
    g2 = make_game("dream", seed=1, human_seat=vid)  # 同 seed 同角色分布——该座仍为村民且为人类
    assert next(p for p in g2.players if p.id == vid).role == "村民"
    g2["dreamer"] = vid
    comm2 = _RecComm()
    settle.settle_chain(g2, comm2, [{"pid": vid, "cause": "夜刀", "lw": True}], scene="dawn")
    assert any("免疫" in t for t in comm2.log), "人类梦游者应看到免疫日志"
    assert settle._immune(g2, next(p for p in g2.players if p.id == vid), "枪杀", "exile") is False
def test_p02_gun_negation_holds(fake_env):
    """P-02（枪口否定）：'不开枪X号''我拒绝开枪X号' → None＝压枪（正例×2）；裸号可解析（反例）；'压枪'无数字→None（边界）。"""
    g = make_game()
    h = _role(g, "猎人")
    alive_ids = [q.id for q in g.players if q.alive]
    for raw in ("不开枪" + str(alive_ids[0]), "我拒绝开枪" + str(alive_ids[0])):
        fake_env.raw["gun"] = raw
        assert settle.decide_gun_target(g, None, h) is None, raw
    fake_env.raw["gun"] = str(alive_ids[0])
    assert settle.decide_gun_target(g, None, h) == alive_ids[0]
    fake_env.raw["gun"] = "压枪"
    assert settle.decide_gun_target(g, None, h) is None


# ── v22.1 大改批5：金丝雀补杀（存活变异→必杀测试）──
def test_n7_dreamer_immune_to_dawn_gunshot():
    """N-7：梦游者天亮对夜间归属死因（含枪杀）免疫；放逐/非 dawn 不免疫；链上免疫＝不结算。金丝雀补杀：天亮枪伤免疫失效。"""
    from engine import settle as S
    from util import make_game as mk
    g = mk(); p = g.players[0]; g["dreamer"] = p.id
    for c in ("夜刀", "双刀", "毒杀", "枪杀"):
        assert S._immune(g, p, c, "dawn") is True, c
    assert S._immune(g, p, "放逐", "dawn") is False and S._immune(g, p, "枪杀", "exile") is False
    settled = S.settle_chain(g, None, [{"pid": p.id, "cause": "枪杀"}], scene="dawn")
    assert p.alive is True and settled == [] and not any(d["pid"] == p.id for d in g.deaths)


def test_poisoned_gunner_cannot_shoot():
    """枪权白名单：毒死的枪手不能开枪（白天无枪响）。金丝雀补杀：抑制白名单失效。"""
    from engine import settle as S, ports
    from util import make_game as mk
    from fake_decider import FakeDecider as FakeDecider
    import config
    bid = next((b for b, spec in config.BOARDS.items() if any(r in S.GUNNERS for r in (spec.get("gods") or []) + (spec.get("wolves") or []))), "classic")
    g = mk(bid); h = next((p for p in g.players if p.role in S.GUNNERS), None)
    assert h is not None, "无枪手板"
    class _Gun(FakeDecider):
        def ai_decide(self, g_, p_, phase, extra_task="", temperature=None, max_tokens=None):
            return {"content": str(next(q.id for q in g_.players if q.id != p_.id and q.alive))}
    ports.install_fake(_Gun())
    S.settle_chain(g, None, [{"pid": h.id, "cause": "毒杀"}], scene="dawn")
    assert h.alive is False and not any(d["cause"] == "枪杀" for d in g.deaths), "毒死的枪手开枪了"


def test_win_check_stops_chain_before_next_death():
    """胜负穿插：一死即判胜负；已分胜负立即停链，后续事件不再结算。金丝雀补杀：胜负判定被跳过。"""
    import config
    from engine import settle as S
    from util import make_game as mk
    g = mk()
    wolves = [p for p in g.players if p.role in config.WOLF_TEAM_ROLES]
    for w in wolves[1:]: w.alive = False
    v = next(p for p in g.players if p.role == "村民")
    S.settle_chain(g, None, [{"pid": wolves[0].id, "cause": "夜刀"}, {"pid": v.id, "cause": "毒杀"}], scene="dawn")
    assert wolves[0].alive is False and g.winner and v.alive is True, "胜负已定后链上后续死亡不得结算"
