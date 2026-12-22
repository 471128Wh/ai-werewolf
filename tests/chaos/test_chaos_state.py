# -*- coding: utf-8 -*-
"""混沌（Q-38／S22-03）：可复现与序不变量。"""
import copy
from util import make_game
from engine import state, glog
from engine import events as E
def test_chaos_same_seed_same_game():
    a = state.new_game(board_id="classic", human_seat=None, rotation_seed=42)
    b = state.new_game(board_id="classic", human_seat=None, rotation_seed=42)
    assert [p.role for p in a.players] == [p.role for p in b.players]
    assert a["wolf_strategy"] == b["wolf_strategy"] and a["wolf_jumper"] == b["wolf_jumper"]
    assert a.to_dict() == b.to_dict()
def test_chaos_deepcopy_equivalent_and_independent():
    g = make_game("classic", seed=5)
    g["day"] = 2
    g["speeches"].append({"day": 1, "pid": 3, "text": "x", "tag": "发言"})
    g2 = copy.deepcopy(g)
    assert g2.to_dict() == g.to_dict()
    g2["day"] = 7
    assert g["day"] == 2 and g2["day"] == 7
def test_chaos_snapshot_query_copies_and_event_seq_monotonic():
    g = make_game("classic", seed=5)
    for i in range(50):
        glog.log_decision(g, "decide", 1, basis=f"b{i}", raw="r", parsed=str(i), state={"i": i})
    q = glog.query(g)
    q[0]["basis"] = "篡改"
    assert glog.query(g)[0]["basis"] == "b0", "检索返回拷贝，不暴露存储"
    if hasattr(E, "emit"):
        seqs = [E.emit(g, "x", 1).seq for _ in range(20)]
        assert seqs == sorted(seqs) and len(set(seqs)) == 20
    else:
        assert len(glog.query(g)) == 50
