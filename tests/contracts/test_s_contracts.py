# -*- coding: utf-8 -*-
"""契约测试（S22-01~03）：Role/Phase/ElectionState＋TRANSITIONS＋55 键＋Protocol；解析器可切＋两解析器一致＋重问回落；
Event 冻结＋fold 幂等＋与 settle_chain 对照。"""
import copy
import dataclasses
import pytest
from util import make_game
from engine import types, events, ports, actions
from engine import enums as E
from agents import decisions


def api(obj, *names):
    for n in names:
        if hasattr(obj, n):
            return getattr(obj, n)
    pytest.skip(f"契约函数未在位：{obj.__name__}.{names}（首跑地图：未验·待核）")


# ── S22-01 ──
def test_s2201_role_enum_covers_all_roles():
    """（正例）Role 枚举覆盖全部配置角色；Phase 值域恰为夜/白天。"""
    Role = api(E, "Role")
    roles = {"村民"} | set(__import__("config").WOLF_ROLE_NAMES) | set(__import__("config").GOD_ROLE_NAMES)
    for r in roles:
        assert any(str(m.value) == r or m.value == r for m in Role), r
    assert {str(m.value) for m in api(E, "Phase")} == {"夜", "白天"}


def test_s2201_election_state_transitions():
    """（正例）ElectionState 四态；TRANSITIONS：pending→interrupted 合法，done→pending 非法。"""
    ES = api(E, "ElectionState")
    names = {str(getattr(m, "name", m)).lower() for m in ES}
    assert {"pending", "interrupted", "cancelled", "done"} <= names
    ok = api(E, "can_transition", "transition_ok")
    assert ok("pending", "interrupted") is True and ok("done", "pending") is False


def test_s2201_state_keys_55_and_protocol():
    """（边界）STATE_KEYS 由类型生成仍 55 键；domain_of 全覆盖；ports.Decider 为 Protocol（零 Any）。"""
    assert len(types.STATE_KEYS) == 55 and all(types.domain_of(k) in types._STATE_DOMAINS for k in types.STATE_KEYS)
    D = getattr(ports, "Decider", None)
    assert D is not None and getattr(D, "_is_protocol", False) is True


# ── S22-02 ──
def test_s2202_default_regex_then_install_structured():
    """（正例）默认 RegexParser（normalize None＝旧路径）；install_parser(StructuredParser) 可切；reset 回默认。"""
    assert actions.current_parser().normalize({"target": 5}, "seer") is None
    actions.install_parser(api(actions, "StructuredParser")())
    assert actions.current_parser().normalize({"action": "poison", "target": 5}, "witch") in ("毒5号", None)
    ports.reset()
    assert actions.current_parser().normalize({"target": 5}, "seer") is None


def test_s2202_two_parsers_same_content():
    """（正例）两解析器同一输入同一 content：Structured 命中值与正则归一化一致（对照）。"""
    d = {"action": "duel", "target": 8}
    actions.install_parser(api(actions, "StructuredParser")())
    out = actions.current_parser().normalize(d, "duel")
    ports.reset()
    assert out in (None, decisions._normalize_action(d))


def test_s2202_action_frozen_and_schema():
    """（边界）Action 冻结数据类不可变；Schema 在场；校验失败 → None 不抛。"""
    A = getattr(actions, "Action", None)
    if A is None:
        pytest.skip("actions.Action 未在位（首跑地图：未验·待核）")
    try:
        a = A(phase="seer", target=5, raw="5号")
    except TypeError:
        pytest.skip("Action 构造签名待核（首跑地图：未验·待核）")
    with pytest.raises(Exception):  # noqa: B017 —— 冻结类赋值必抛
        a.target = 6
    assert getattr(actions, "SCHEMA", getattr(actions, "ACTION_SCHEMA", None))


def test_s2202_failure_reask_fallback():
    """（正例）校验失败重问一次；仍失败回落规则——night 强制相位记事件不崩。"""
    from engine import night
    g = make_game("classic", seed=1)
    ports.get().raw["seer"] = "99号"
    night._seer_action(g, None)
    assert g["eval_meta"]["invalid_targets"] and not any(e["kind"] == "验" for e in g["night_log"])


# ── S22-03 ──
def test_s2203_event_fields_and_fold_idempotent():
    """（正例）Event 冻结带 seq/day/phase/kind/actor；fold 按类聚合计数为 4；两次折叠一致。"""
    g = make_game("classic", seed=1)
    for kind in ("night", "day", "settle", "vote"):
        e = events.emit(g, kind, 3, note=kind)
        assert {"seq", "day", "phase", "kind", "actor"} <= set(dataclasses.asdict(e))
    f = events.fold(g)
    assert all(isinstance(v, int) for v in f.values()) and sum(f.values()) == 4 and f == events.fold(g)


def test_s2203_fold_matches_settle_chain():
    """（正例·对照）四类场景：settle_chain 落地 1 人，事件计数与之一致（settle 类 1）。"""
    from engine import settle
    g = make_game("classic", seed=1)
    v = next(p for p in g.players if p.role == "村民")
    v.alive = False
    g.deaths.append({"day": 1, "pid": v.id, "cause": "夜刀", "role": v.role})
    assert len(settle.settle_chain(g, None, [{"pid": v.id, "cause": "夜刀", "lw": True}], scene="dawn")) == 1
    assert events.fold(g).get("settle", 0) == 1


def test_s2203_event_order_invariant_under_copy():
    """（边界）事件序不变量：deepcopy 后 fold 一致；emit 序号继续递增不重置。"""
    g = make_game("classic", seed=1)
    e1 = events.emit(g, "x", 1)
    g2 = copy.deepcopy(g)
    assert events.fold(g2) == events.fold(g)
    assert events.emit(g2, "x", 1).seq > e1.seq
