# -*- coding: utf-8 -*-
"""记忆闭环＋v18.2 P2-1：偏置上限 / 宪法口吻 / 言行核对（只比每日首轮放逐）。"""
from util import make_game
from engine import state, recall
def _game():
    return state.new_game(board_id="classic", human_seat=None, rotation_seed=1)
def test_update_clamps_and_rejects():
    g = _game()
    viewer = g.players[0]
    other = g.players[1]
    n = recall.update_beliefs(g, viewer, [{"target": other.id, "delta": 99}])
    assert n == 1
    assert g.beliefs[viewer.id][other.id] == 7  # BIAS_CEIL 字面锁定
    assert recall.update_beliefs(g, viewer, [{"target": 99, "delta": 1}]) == 0  # 非法座位
    assert recall.update_beliefs(g, viewer, [{"target": viewer.id, "delta": 1}]) == 0  # 自己
    other.alive = False
    assert recall.update_beliefs(g, viewer, [{"target": other.id, "delta": 1}]) == 0  # 死者
def test_tone_is_prior_not_conclusion():
    g = _game()
    viewer = g.players[0]
    recall.update_beliefs(g, viewer, [{"target": g.players[1].id, "delta": 1}])
    text = recall.render_beliefs(g, viewer)
    assert "先听他发言" in text and "必须拿本局证据" in text  # 宪法口吻（金丝雀锚点）
def test_fact_check_catches_vote_lies():
    g = _game()
    v = g.players[0]
    g["speeches"].append({"day": 1, "pid": v.id, "text": "我投5号", "tag": "发言"})
    g.votes.append({"day": 1, "kind": "放逐", "ballots": {v.id: 3}, "tally": "x"})
    assert recall.fact_check(g), "嘴上投5实际投3必须被抓"
def test_fact_check_pk_not_compared():
    """P2-1：PK 票不进行言核对（'放逐PK' 被排除）。"""
    g = _game()
    v = g.players[0]
    g["speeches"].append({"day": 1, "pid": v.id, "text": "我投5号", "tag": "发言"})
    g.votes.append({"day": 1, "kind": "放逐PK", "ballots": {v.id: 3}, "tally": "x"})
    assert not recall.fact_check(g)
def test_claims_table_extracts():
    g = _game()
    g["speeches"].append({"day": 1, "pid": 2, "text": "我是预言家，昨晚验了5号是狼", "tag": "发言"})
    rows = recall.claims_table(g)
    assert any("预言家" in r for r in rows)
    assert any("5号" in r for r in rows)
