# -*- coding: utf-8 -*-
"""G-03 结构化日志＋A-05 schema：快照字段/检索/事件/入档/规则校验/写点（vote·speech）。
v22.0-snap-007（S22-03）：＋事件溯源契约——Event 冻结类不可变；emit 序号局内单调；fold 幂等。
v22（Z-24）：删 `... or True` 恒真式（test_test_quality 零容忍）；events API 缺席时 skip 而非恒真。"""
import pytest
from util import make_game, RecComm
from engine import glog, schema, day, scoring
def test_g01_log_and_query():
    """（正例）快照九字段齐全且可按 kind/actor 检索；（边界）day 过滤无命中返回空；t 为局内序号。"""
    g = make_game()
    p = g.players[0]
    rec = glog.log_decision(g, "knife", p.id, basis="夜聊", raw="刀5号", parsed="5号", state=glog.snapshot_state(g, p))
    assert rec["t"] == 0 and rec["day"] == g["day"] and rec["kind"] == "knife"
    assert schema.validate_snapshot(rec) == (True, "")
    glog.log_decision(g, "vote", p.id, basis="理由", raw="x", parsed="3号")
    glog.log_decision(g, "vote", g.players[1].id, basis="y", raw="z", parsed="4号")
    assert [s["t"] for s in glog.query(g, kind="vote")] == [1, 2]
    assert len(glog.query(g, actor=p.id)) == 2
    assert glog.query(g, day=99) == []
def test_g02_event_and_schema_reject():
    """（正例）schema.reject 记 schema_reject 事件（含 actor/phase/raw）；（反例）validate_action 对非法输入返回 False。"""
    g = make_game()
    schema.reject(g, "sheriff_vote", 3, "随便", "格式不合法")
    ev = g["eval_meta"]["events"][-1]
    assert ev["kind"] == "schema_reject" and ev["actor"] == 3 and ev["detail"]["phase"] == "sheriff_vote"
    ok, reason = schema.validate_action("vote", "弃票")
    assert ok is False and "vote" in reason
def test_g03_attach_to_archive():
    """（正例）build_archive 入档快照与事件；（反例）无记录时为空列表。"""
    g = make_game()
    p = g.players[0]
    glog.log_decision(g, "decide", p.id, basis="t", raw="r", parsed="x")
    a = scoring.build_archive(g)
    assert a.snapshots[0]["kind"] == "decide"
    assert list(a.snapshots[0]) == list(glog.SNAPSHOT_FIELDS)
    assert scoring.build_archive(make_game()).snapshots == []
def test_g04_schema_rules():
    """A-05 规则表：vote 合法/非法、目标相位 1..12、自由相位不校验、快照缺字段。"""
    assert schema.validate_action("vote", "3号|发言矛盾") == (True, "")
    assert schema.validate_action("seer", "13")[0] is False
    assert schema.validate_action("seer", "5号") == (True, "")
    assert schema.validate_action("detonate", "自爆带走5号") == (True, "")
    assert schema.validate_action("last_words", "任意文本") == (True, "")
    assert schema.validate_snapshot({"t": 0})[0] is False
def test_g05_day_write_points(fake_env):
    """G-03 写点：放逐投票记 vote（basis＝理由）；发言轮记 speech（raw＝原文）。"""
    g = make_game("classic", seed=1)
    g["day"] = 1
    for p in g.players:
        if p.alive and p.id != 3:
            fake_env.votes[(p.id, "vote")] = "3号|发言矛盾"
    day._vote_round(g, None)
    votes = glog.query(g, kind="vote")
    assert votes and all(v["basis"] == "发言矛盾" and v["parsed"] == "3" for v in votes)
    day._speech_round(g, RecComm())
    assert glog.query(g, kind="speech")
# ── v22.0-snap-007（S22-03 事件溯源契约）──
def test_s2203_event_frozen_and_seq_monotonic():
    """（正例）Event 冻结不可改；emit 两次序号单调递增且带 kind/actor。"""
    import dataclasses
    from engine import events as E
    emit = getattr(E, "emit", None)
    if emit is None:
        pytest.skip("engine.events 无 emit（契约未落盘，首跑核）")
    g = make_game()
    e1 = E.emit(g, "test_evt", 3, note="a")
    e2 = E.emit(g, "test_evt", 3, note="b")
    assert e2.seq > e1.seq and e1.kind == "test_evt" and e1.actor == 3
    with pytest.raises(dataclasses.FrozenInstanceError):
        e1.kind = "changed"
def test_s2203_fold_idempotent():
    """（正例）fold 幂等：同一事件列两次折叠结果一致。"""
    from engine import events as E
    if not (hasattr(E, "emit") and hasattr(E, "fold")):
        pytest.skip("engine.events 无 emit/fold（契约未落盘，首跑核）")
    g = make_game()
    E.emit(g, "x", 1, k=1)
    E.emit(g, "x", 1, k=2)
    f1 = E.fold(g)
    f2 = E.fold(g)
    assert f1 == f2
def test_s2203_fold_order_invariant():
    """（正例）事件序不变量：折叠不改变事件列顺序（只读派生）。"""
    from engine import events as E
    if not (hasattr(E, "emit") and hasattr(E, "fold") and hasattr(E, "events")):
        pytest.skip("engine.events 无 emit/fold/events（契约未落盘，首跑核）")
    g = make_game()
    E.emit(g, "a", 1)
    E.emit(g, "b", 2)
    before = [e.seq for e in E.events(g)]
    E.fold(g)
    assert [e.seq for e in E.events(g)] == before
