# -*- coding: utf-8 -*-
"""F-01（G-9 读法 B）退水者投票权：首轮只有从未上警者有票；PK 除对决台名单外都有票（含退水者与首轮投票者）。
三例：首轮判定／PK 判定／两阶段整合（_election_vote）。"""
from util import make_game
from engine import day
def _role(g, role):
    return next(p for p in g.players if p.role == role)
def test_f01_first_round_only_non_runners():
    """首轮（正例）：上过警者无票、未上警者有票；（边界）runup 后 ever_ran_for_sheriff 写入。"""
    g = make_game("classic", seed=1)
    seer = _role(g, "预言家")
    wolf = _role(g, "狼人")
    runners = day._election_runup(g, None)  # fake election '不上' → 仅 T0 预言家
    assert runners == [seer.id] and g["ever_ran_for_sheriff"] == {seer.id: True}
    assert day._can_vote_sheriff(g, seer.id, "first") is False
    assert day._can_vote_sheriff(g, wolf.id, "first") is True
    assert day._can_vote_sheriff(g, wolf.id, "pk") is True  # 无对决台名单时全员有票
def test_f01_pk_round_withdrawer_has_vote():
    """PK（正例）：对决台无票；退水者（上过警后退出）与其余存活者都有票；（边界）非法 stage 抛 ValueError。"""
    import pytest
    g = make_game("classic", seed=1)
    seer, wolf = _role(g, "预言家"), _role(g, "狼人")
    other = next(q.id for q in g.players if q.id not in (seer.id, wolf.id))  # v22.0-snap-007 修订：seed=1 时 3 号是预言家，硬编码失效
    g["ever_ran_for_sheriff"] = {seer.id: True, wolf.id: True, other: True}
    g["pk_candidates"] = [seer.id, wolf.id]
    assert day._can_vote_sheriff(g, seer.id, "pk") is False
    assert day._can_vote_sheriff(g, other, "pk") is True, "退水者在 PK 有票（读法 B）"
    assert day._can_vote_sheriff(g, other, "first") is False, "退水者在首轮无票"
    with pytest.raises(ValueError):
        day._can_vote_sheriff(g, other, "final")
def test_f01_election_vote_two_stages(fake_env):
    """两阶段整合：首轮投票人＝未上警者；平票写 pk_candidates；PK 投票人含退水者；两轮仍平票→无警长。"""
    g = make_game("classic", seed=1)
    seer, wolf = _role(g, "预言家"), _role(g, "狼人")
    other = next(q.id for q in g.players if q.id not in (seer.id, wolf.id))  # v22.0-snap-007 修订：seed=1 时 3 号是预言家，硬编码失效
    other2 = next(q.id for q in g.players if q.id not in (seer.id, wolf.id, other))  # v22.0-snap-007 修订：两名退水者 → 首轮 8 票可平票（9 票奇数不可能平）
    g["ever_ran_for_sheriff"] = {seer.id: True, wolf.id: True, other: True, other2: True}
    stay = [seer.id, wolf.id]
    others = [q.id for q in g.players if q.id not in stay and q.id not in (other, other2)]
    for i, q in enumerate(others):
        fake_env.votes[(q, "sheriff_vote")] = f"{stay[i % 2]}号|看发言"  # 8 票四四开 → 平票
    fake_env.votes[(other, "sheriff_vote")] = f"{stay[0]}号|看发言"  # PK 轮：退水者有票——8+2=10 票五五开 → 仍平票
    fake_env.votes[(other2, "sheriff_vote")] = f"{stay[1]}号|看发言"
    day._election_vote(g, None, stay, stay)
    kinds = [v["kind"] for v in g.votes]
    assert kinds == ["警长", "警长PK"]
    assert set(g["pk_candidates"]) == set(stay)
    assert other not in g.votes[0]["ballots"], "退水者首轮无票"
    assert other in g.votes[1]["ballots"], "退水者 PK 有票"
    assert g["sheriff"] is None and g["sheriff_election_done"] is True
    assert any(s.get("tag") == "警长PK" for s in g["speeches"]), "PK-1：平票后有 PK 发言"
