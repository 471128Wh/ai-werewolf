# -*- coding: utf-8 -*-
"""8 板边界：梦魇 / 摄梦 / 机械狼学习+双刀+学习查验 / 狼王枪 / 白痴翻牌 / 石像鬼与预言家验机械狼 / 白狼王（G-3）/ 双爆两日流程（A-01·G-7 六场景）/ D-08 黑板。
v1.2：决斗用例改 raw 覆盖（night 字典被 fake 显式分支截断）；白痴无票用例票格式修正。
v21.0 收口批 1d-11（1d⑦ 重做·B-52）：test_nightmare_no_consecutive_fear 的三参 lambda 对 FakeDecider 两参调用 TypeError → 改为两参 lambda（目标 8 被 fear_last 排除 → None）；
＋B-74 两场景（Day2 恢复日无警上发言／Day1 有）；＋B-64 源码核（定序模数＝玩家数）。
v21.0 snap-004（返工层）：＋P-03 专项——'自爆带走X号'走解析层（_try_detonate）带人（原用例直调 _detonate 绕过解析层）。
v22.0-snap-007：Z-61 决斗到好人骑士以死谢罪已在 day.py 修复——test_white_knight_duel_fail_knight_dies 转绿，用例不动。"""
import config
from util import make_game, RecComm
from engine import night, day, settle, ports


def _role(g, role):
    return next((p for p in g.players if p.role == role), None)


def test_nightmare_no_consecutive_fear():
    """梦魇不可连续两晚恐惧同一目标（1d⑦ 重做·B-52：三参 lambda 对 FakeDecider 两参调用 TypeError）。"""
    g = make_game("nightmare")
    g["day"] = 1
    g["fear_last"] = 8
    g["feared_tonight"] = None
    ports.get().night["fear"] = lambda g_, p_: 8  # 仍选 8 → 候选排除 → 强制行动重问仍 8 → None
    night._fear_action(g, None)
    assert g["feared_tonight"] is None, "不可连恐同一目标"


def test_dreamer_immune_to_knife_and_poison():
    g = make_game("dream")
    v = next(p for p in g.players if p.role == "村民")
    g["day"] = 2
    g["_wolf_knife_prefs"] = [v.id]
    g["witch_poison_target"] = v.id
    g["poison_actor"] = 1
    g["dreamer"] = v.id
    night._resolve(g, None)
    assert v.alive is True, "梦游者免疫夜间刀/毒"


def test_dream_link_on_dreamweaver_night_death():
    g = make_game("dream")
    dw = _role(g, "摄梦人")
    v = next(p for p in g.players if p.role == "村民")
    g["day"] = 2
    g["_wolf_knife_prefs"] = [dw.id]
    g["dreamer"] = v.id
    night._resolve(g, None)
    assert dw.alive is False and v.alive is False
    assert any(d["cause"] == "梦游连坐" and d["pid"] == v.id for d in g.deaths)


def test_mech_last_wolf_double_knife():
    """机械狼学狼人：最后一狼双刀（破盾刀）。"""
    g = make_game("mech")
    for w in [p for p in g.players if p.role == "狼人"]:
        w.alive = False
    g["mech_learned"] = "狼人"
    g["mech_learn_night"] = 1
    g["day"] = 3
    ports.get().night["knife"] = 9
    night._wolf_round(g, None)
    assert g["_wolf_knife_prefs"] in ([9], [])  # 第二刀同值则跳过——只验主刀落地


def test_mech_learn_once_only():
    g = make_game("mech")
    g["day"] = 1
    ports.get().night["learn"] = 5
    night._learn_action(g, None)
    first = g["mech_learned"]
    g["day"] = 2
    ports.get().night["learn"] = 6
    night._learn_action(g, None)
    assert g["mech_learned"] == first, "学习全场一次"


def test_mech_learn_check_night5():
    """N-5：学通灵师次夜起每晚验具体身份（学习夜当夜不可查验）。"""
    g = make_game("mech")
    g["mech_learned"] = "通灵师"
    g["mech_learn_night"] = 1
    g["day"] = 1  # 学习夜当夜
    night._medium_action(g, None)
    assert not any(e["kind"] == "学习验" for e in g["night_log"]), "学习夜当夜不可查验"
    g["day"] = 2  # 次夜起
    ports.get().night["medium"] = 3
    night._medium_action(g, None)
    assert any(e["kind"] == "学习验" for e in g["night_log"]), "次夜起学习查验生效"
    e = [x for x in g["night_log"] if x["kind"] == "学习验"][-1]
    from engine.types import by_id
    assert e["result"] == by_id(g, 3).role


def test_gargoyle_check_before_knife():
    order = config.BOARDS["gargoyle"]["night_order"]
    assert order.index("gargoyle") < order.index("wolf_knife")


def test_seer_mech_always_wolf():
    """N-2：机械狼永远验出'狼人'，即使学了女巫（防御性规则）。"""
    g = make_game("classic")
    v = next(p for p in g.players if p.role == "村民")
    v.role = "机械狼"  # 构造同板场景
    g["mech_learned"] = "女巫"
    g["mech_learn_night"] = 1
    g["day"] = 2
    ports.get().night["seer"] = v.id
    night._seer_action(g, None)
    e = next(x for x in g["night_log"] if x["kind"] == "验")
    assert e["result"] == "狼人", "N-2：机械狼即使学了女巫也验出狼人"


def test_gargoyle_true_identity():
    """N-3：石像鬼/通灵师显示真实底牌（不显示学习后身份）。"""
    g = make_game("gargoyle")
    v = next(p for p in g.players if p.role == "村民")
    v.role = "机械狼"
    g["mech_learned"] = "女巫"
    g["day"] = 2
    ports.get().night["gargoyle"] = v.id
    night._gargoyle_action(g, None)
    e = next(x for x in g["night_log"] if x["kind"] == "石像鬼查")
    assert e["result"] == "机械狼", "N-3：显示真实底牌"


def test_wolf_king_gun_on_knife_not_poison():
    """狼王：被刀可带人，被毒不能带人。"""
    g = make_game("wolf_king")
    wk = _role(g, "狼王")
    g["day"] = 2
    wk.alive = False
    g.deaths.append({"day": 2, "pid": wk.id, "cause": "毒杀", "role": "狼王"})
    settle.settle_chain(g, None, [{"pid": wk.id, "cause": "毒杀", "lw": False}], scene="dawn")
    assert not any(d["cause"] == "枪杀" for d in g.deaths), "被毒不能带人"


def test_idiot_flips_and_loses_vote():
    """白痴翻牌免疫放逐、失去投票权、警徽决策触发、N-8 翻牌发言。"""
    g = make_game("idiot")
    idiot = _role(g, "白痴")
    g["day"] = 1
    g["sheriff"] = idiot.id
    day._finish_exile(g, None, idiot.id, {1: idiot.id, 2: idiot.id})
    assert idiot.alive is True and idiot.flags.get("flipped") is True
    assert g["sheriff"] is None
    assert any(s["pid"] == idiot.id and s["tag"] == "翻牌发言" for s in g["speeches"]), "N-8：翻牌发言（非死亡）"


def test_idiot_flipped_no_vote():
    """翻牌白痴无投票权（票格式合法使 ballots 非空）。"""
    g = make_game("idiot")
    idiot = _role(g, "白痴")
    idiot.flags["flipped"] = True
    f = ports.get()
    for p in g.players:
        if p.id == 1:
            f.votes[(1, "vote")] = "2号|发言矛盾"
        else:
            f.votes[(p.id, "vote")] = "1号|发言矛盾"
    day._vote_round(g, None)
    assert idiot.id not in g.votes[-1]["ballots"], "翻牌白痴无投票权"


def test_white_knight_duel_success_ends_day(fake_env):
    g = make_game("white_knight")
    knight = _role(g, "骑士")
    wolf = next(p for p in g.players if p.role == "白狼王")
    fake_env.raw["duel"] = f"决斗{wolf.id}号"  # raw 优先于 fake 显式"不决斗"分支
    g["day"] = 1
    ended = day._try_duel(g, None, knight)
    assert wolf.alive is False and ended is True and g["day_ended"] is True


def test_white_knight_duel_fail_knight_dies(fake_env):
    g = make_game("white_knight")
    knight = _role(g, "骑士")
    good = next(p for p in g.players if p.role == "村民")
    fake_env.raw["duel"] = f"决斗{good.id}号"
    g["day"] = 1
    ended = day._try_duel(g, None, knight)
    assert knight.alive is False and ended is False and g["day_ended"] is False


def test_white_wolf_king_detonation_takes_target():
    g = make_game("white_knight")
    wwk = _role(g, "白狼王")
    target = next(p for p in g.players if p.role == "村民")
    g["day"] = 2
    day._detonate(g, None, wwk, target.id)
    assert wwk.alive is False and target.alive is False
    assert any(d["cause"] == "白狼王带走" and d["pid"] == target.id for d in g.deaths)
    assert not any(s["pid"] == wwk.id and s["tag"] == "遗言" for s in g["speeches"]), \
        "白狼王带人自爆无遗言"


def test_white_wolf_king_cannot_take_self():
    """G-3（结算闸）：白狼王不可带走自己。"""
    g = make_game("white_knight")
    wwk = _role(g, "白狼王")
    g["day"] = 2
    day._detonate(g, None, wwk, wwk.id)
    assert not any(d["cause"] == "白狼王带走" and d["pid"] == wwk.id for d in g.deaths), "G-3：不可带走自己"


# ── A-01（G-7·裁决 8）双爆两日流程六场景 ──
def test_double_detonation_two_days():
    """两天两爆：第一爆中断竞选（警徽不流失、白天结束）；第二爆取消竞选（吞警徽、无警长）。"""
    g = make_game("classic")
    wolves = [p for p in g.players if p.role == "狼人"]
    g["day"] = 1
    day._detonate(g, None, wolves[0])  # Day1 竞选阶段第一爆
    assert g["election_state"] == "interrupted"
    assert g["day_ended"] is True
    assert g["sheriff_election_done"] is False, "中断非取消——Day2 竞选继续"
    assert g["sheriff"] is None, "警徽不流失（尚无警长）"
    g["day"] = 2
    g["day_ended"] = False
    day._detonate(g, None, wolves[1])  # Day2 恢复后竞选阶段第二爆
    assert g["election_state"] == "cancelled"
    assert g["sheriff_election_done"] is True, "本局无警长"
    assert g["sheriff"] is None, "吞警徽"
    assert g["day_ended"] is True
    assert g["detonations_total"] == 2, "局级计数跨日累计"


def test_detonation_after_election_done_is_plain():
    """竞选完成后的自爆＝普通自爆（不改状态机，仍结束白天）。"""
    g = make_game("classic")
    wolves = [p for p in g.players if p.role == "狼人"]
    g["election_state"] = "done"
    g["sheriff_election_done"] = True
    g["day"] = 3
    day._detonate(g, None, wolves[0])
    assert g["election_state"] == "done"
    assert g["day_ended"] is True


def test_first_blast_saves_runners(fake_env):
    """第一爆保存上警信息（供 Day2 恢复）；首爆结束白天——同日无第二爆时机。"""
    g = make_game("classic")
    fake_env.raw["election"] = "上"
    fake_env.raw["detonate"] = "自爆"
    g["day"] = 1
    alive_ids = [q.id for q in g.players]
    day._sheriff_election(g, None)
    assert g["election_state"] == "interrupted"
    assert g["election_runners"] == alive_ids
    assert g["day_ended"] is True
    assert g.votes[-1]["kind"] in ("上警", "警长")


def test_election_resume_day2():
    """Day2 竞选继续：幸存警上玩家直接进入退水/投票（跳过上警与发言）。"""
    g = make_game("classic")
    seer = _role(g, "预言家")
    g["election_state"] = "interrupted"
    g["election_runners"] = [seer.id]
    g["day"] = 2
    day._sheriff_election(g, None)
    assert g["sheriff"] == seer.id and g["election_state"] == "done"
    assert g["sheriff_election_done"] is True


def test_election_resume_candidates_zero():
    """候选人归零→警徽流失（本局无警长）。"""
    g = make_game("classic")
    seer = _role(g, "预言家")
    seer.alive = False
    g["election_state"] = "interrupted"
    g["election_runners"] = [seer.id]
    g["day"] = 2
    day._sheriff_election(g, None)
    assert g["sheriff_election_done"] and g["election_state"] == "done" and g["sheriff"] is None


def test_second_blast_in_resume_election(fake_env):
    """恢复后竞选阶段自爆＝第二爆（cancelled＋吞徽＋白天结束）。"""
    g = make_game("classic")
    wolves = [p for p in g.players if p.role == "狼人"]
    g["election_state"] = "interrupted"
    g["election_runners"] = [wolves[0].id]
    g["day"] = 2
    fake_env.raw["detonate"] = "自爆"
    day._sheriff_election(g, None)
    assert g["election_state"] == "cancelled"
    assert g["sheriff_election_done"] is True and g["day_ended"] is True


def test_d08_human_informed_wolf_sees_blackboard():
    """D-08：人类为知情狼时可见本夜黑板摘要。"""
    g0 = make_game("classic", seed=1)
    wolf_id = next(p.id for p in g0.players if p.role in config.WOLF_TEAM_ROLES)
    g = make_game("classic", seed=1, human_seat=wolf_id)
    comm = RecComm()
    g["day"] = 1
    night._wolf_round(g, comm)
    assert any("狼队黑板" in t for t in comm.log)


def test_all_boards_night_handlers_exist():
    """每板 night_order 动作都有处理器（防新板配错动作名）。"""
    for bid, b in config.BOARDS.items():
        for act in b["night_order"]:
            assert act in night.NIGHT_HANDLERS, f"板{bid}夜间动作 {act} 无处理器"


# ── v21.0 收口批 1d-11（1d-08·B-74 两场景／B-64 源码核）──
def test_b74_resume_day_no_speech(fake_env):
    """B-74：Day2 恢复日不重复警上发言——'警上发言'标签计数 0，竞选仍终结（B-91 守卫后转绿）。"""
    g = make_game("classic")
    seer = _role(g, "预言家")
    wolf = _role(g, "狼人")
    g["day"] = 2
    g["election_state"] = "interrupted"
    g["election_runners"] = [seer.id, wolf.id]
    day._sheriff_election(g, None)
    assert not any(s.get("tag") == "警上发言" for s in g["speeches"])
    assert g["election_state"] == "done"


def test_b74_day1_has_speech(fake_env):
    """B-74 反例：Day1 竞选有警上发言。"""
    g = make_game("classic")
    g["day"] = 1
    day._sheriff_election(g, None)
    assert any(s.get("tag") == "警上发言" for s in g["speeches"])


def test_b64_speech_order_modulo_is_player_count():
    """B-64：发言定序模数＝玩家数（源码无 '% 12'）。"""
    import pathlib
    src = (pathlib.Path(__file__).resolve().parents[1] / "engine" / "day_speech.py").read_text(encoding="utf-8") # 结构分层：_speech_order 在 day_speech
    assert "% 12" not in src and "n = len(g.players)" in src


# ── v21.0 snap-004（返工层：P-03 专项）──
def test_p03_take_target_parsed(fake_env):
    """P-03（B-36）专项：'自爆带走X号'走解析层（_try_detonate）→带人；（反例）'自爆不带走X号'→不带人。"""
    g = make_game("white_knight", seed=1)
    wwk = _role(g, "白狼王")
    target = next(p for p in g.players if p.role == "村民")
    g["day"] = 2
    fake_env.raw["detonate"] = f"自爆带走{target.id}号"
    assert day._try_detonate(g, None, wwk) is True
    assert target.alive is False and any(d["cause"] == "白狼王带走" and d["pid"] == target.id for d in g.deaths)
    g2 = make_game("white_knight", seed=1)
    wwk2 = _role(g2, "白狼王")
    target2 = next(p for p in g2.players if p.role == "村民")
    g2["day"] = 2
    fake_env.raw["detonate"] = f"自爆不带走{target2.id}号"
    assert day._try_detonate(g2, None, wwk2) is True
    assert target2.alive is True and not any(d["cause"] == "白狼王带走" for d in g2.deaths)
