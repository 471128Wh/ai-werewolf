# -*- coding: utf-8 -*-
"""守墓人 v2.4 必测（T-1~T-5＋T-7；T-6 在 test_boundary）：
夜间行动、查上一个白天被公投放逐者、仅阵营、Night1 无信息、不回溯、死后不获、feared 死分支已删。"""
from util import make_game
from engine import night


def _gk(g):
    return next(p for p in g.players if p.role == "守墓人")


def _exile(g, day, pid, role):
    g.deaths.append({"day": day, "pid": pid, "cause": "放逐", "role": role, "actor": None})


def _last(g):
    return [x for x in g["night_log"] if x["kind"] == "守墓"][-1]


def test_t1_night1_no_info():
    g = make_game("gargoyle")
    g["day"] = 1
    night._gravekeeper_action(g, None)
    e = _last(g)
    assert e["result"] == "无信息" and e["target"] is None


def test_t2_exiled_wolf_gets_wolf():
    g = make_game("gargoyle")
    g["day"] = 2
    _exile(g, 1, 8, "狼人")  # Day1 放逐 8 号（狼）
    night._gravekeeper_action(g, None)  # Night2
    e = _last(g)
    assert e["result"] == "狼人" and e["target"] == 8


def test_t3_no_exile_no_new_info_no_backfill():
    g = make_game("gargoyle")
    g["day"] = 2
    _exile(g, 1, 8, "狼人")
    night._gravekeeper_action(g, None)  # Night2 得"狼人"
    g["day"] = 3  # Day2 平票无人出局
    night._gravekeeper_action(g, None)  # Night3
    e = _last(g)
    assert e["result"] == "无信息", "不回溯 Day1 的放逐"


def test_t4_exiled_witch_gets_good_no_role_name():
    g = make_game("gargoyle")
    g["day"] = 3
    _exile(g, 2, 5, "女巫")  # Day2 放逐 5 号（女巫）
    night._gravekeeper_action(g, None)  # Night3
    e = _last(g)
    assert e["result"] == "好人"
    assert "女巫" not in str(e["result"]), "仅阵营，不出现具体角色"


def test_t5_knifed_still_gets_info_then_nothing():
    g = make_game("gargoyle")
    gk = _gk(g)
    g["day"] = 2
    _exile(g, 1, 8, "狼人")
    night._gravekeeper_action(g, None)  # Night2 行动时仍存活 → 获信息
    assert len([x for x in g["night_log"] if x["kind"] == "守墓"]) == 1
    gk.alive = False  # Night2 被刀，天亮结算后死亡
    g["day"] = 3
    night._gravekeeper_action(g, None)  # Night3 死后不再行动
    assert len([x for x in g["night_log"] if x["kind"] == "守墓"]) == 1, "死后不获信息"


def test_t7_feared_dead_branch_removed():
    """T-7（A-02/Q-1/裁决 6）：守墓人与梦魇永不同板——feared 分支已删，不阻断验尸。"""
    g = make_game("gargoyle")
    gk = _gk(g)
    g["day"] = 1
    g["feared_tonight"] = gk.id
    night._gravekeeper_action(g, None)
    e = _last(g)
    assert e["result"] == "无信息" and e["actor"] == gk.id
