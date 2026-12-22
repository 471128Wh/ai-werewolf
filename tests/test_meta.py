# -*- coding: utf-8 -*-
"""跨局记忆（方向锁死核心）：恩怨闭环 / 衰减 / 封顶 / 归零 / 视角方向 / 首局短文本 / 持有者过滤（B-03 断言修正）/ 幂等与重放防护（B-02）/ 人类投票者不入恩怨（C-05）。
锁死 v14 血泪方向：恩怨只能"被放逐者→投票者"，绝不能反向。"""
from engine import meta
from util import make_game
def _record_exile(monkeypatch, tmp_path):
    """第 1 局：1 号投票放逐 12 号，12 号带着对 1 号的旧怨进第 2 局。"""
    monkeypatch.setattr(meta, "DATA", tmp_path / "meta.json")
    g0 = make_game(seed=1)
    g0.winner = "好人"
    g0.votes.append({"day": 1, "kind": "放逐", "ballots": {1: 12}, "tally": "12号"})
    g0.deaths.append({"day": 1, "pid": 12, "cause": "放逐", "role": "狼人", "actor": None})
    meta.record_game(g0)
    return g0
def test_meta_beliefs_closed_loop(monkeypatch, tmp_path):
    g0 = _record_exile(monkeypatch, tmp_path)
    g1 = make_game(seed=2)
    meta.apply_meta_to_beliefs(g1)
    holder = next(p for p in g1.players if meta.pkey(g1, p) == meta.pkey(g0, g0.players[11]))
    target = next(p for p in g1.players if meta.pkey(g1, p) == meta.pkey(g0, g0.players[0]))
    assert g1.beliefs[holder.id][target.id] == 6  # 5 + 1，封顶6（金丝雀元锚点）
    assert "旧怨" in g1.belief_reasons[holder.id][target.id]
    # 反向锁：投票者不对被放逐者产生偏置
    assert holder.id not in g1.beliefs.get(target.id, {})
def test_meta_holder_filter(monkeypatch, tmp_path):
    """P0-3（v18.2）：两放逐局不串档——各记各的仇（B-03：断言查仇人名单轴）。"""
    monkeypatch.setattr(meta, "DATA", tmp_path / "meta.json")
    g0 = make_game(seed=1)
    g0.winner = "好人"
    g0.votes.append({"day": 1, "kind": "放逐", "ballots": {1: 12, 3: 12}, "tally": "12号"})
    g0.deaths.append({"day": 1, "pid": 12, "cause": "放逐", "role": "狼人", "actor": None})
    g0.votes.append({"day": 2, "kind": "放逐", "ballots": {1: 8, 12: 8}, "tally": "8号"})
    g0.deaths.append({"day": 2, "pid": 8, "cause": "放逐", "role": "狼人", "actor": None})
    meta.record_game(g0)
    prof_8 = meta._load()[meta.pkey(g0, g0.players[7])]
    targets = {x["target"] for x in prof_8.get("grudges", [])}
    assert targets == {meta.pkey(g0, g0.players[0]), meta.pkey(g0, g0.players[11])}, \
        "8 号仇人只能是 Day2 投他的 1 号与 12 号"
    assert meta.pkey(g0, g0.players[2]) not in targets, "3 号投的是 12 号，不是 8 号的仇人"
def test_grudge_decay(monkeypatch, tmp_path):
    g0 = _record_exile(monkeypatch, tmp_path)
    data = meta._load()
    data["games_total"] = 10  # 旧怨产生于第1局，已过9局 > 5
    meta.save(data)
    g1 = make_game(seed=2)
    meta.apply_meta_to_beliefs(g1)
    holder = next(p for p in g1.players if meta.pkey(g1, p) == meta.pkey(g0, g0.players[11]))
    target = next(p for p in g1.players if meta.pkey(g1, p) == meta.pkey(g0, g0.players[0]))
    assert target.id not in g1.beliefs[holder.id], "旧怨超过 5 局失效"
def test_bias_cap_at_six(monkeypatch, tmp_path):
    import config as cfg
    monkeypatch.setitem(cfg.PERSONAS["meta_weight"], "grudge_bias", 2)
    g0 = _record_exile(monkeypatch, tmp_path)
    g1 = make_game(seed=2)
    meta.apply_meta_to_beliefs(g1)
    holder = next(p for p in g1.players if meta.pkey(g1, p) == meta.pkey(g0, g0.players[11]))
    target = next(p for p in g1.players if meta.pkey(g1, p) == meta.pkey(g0, g0.players[0]))
    assert g1.beliefs[holder.id][target.id] == 6, "5+2=7 必须被封顶到 6"
def test_zero_bias_writes_no_reason(monkeypatch, tmp_path):
    import config as cfg
    monkeypatch.setitem(cfg.PERSONAS["meta_weight"], "grudge_bias", 0)
    g0 = _record_exile(monkeypatch, tmp_path)
    g1 = make_game(seed=2)
    meta.apply_meta_to_beliefs(g1)
    holder = next(p for p in g1.players if meta.pkey(g1, p) == meta.pkey(g0, g0.players[11]))
    target = next(p for p in g1.players if meta.pkey(g1, p) == meta.pkey(g0, g0.players[0]))
    assert target.id not in g1.beliefs[holder.id], "bias=0 不改分"
    assert target.id not in g1.belief_reasons[holder.id], "bias=0 不写理由"
def test_familiar_direction(monkeypatch, tmp_path):
    g0 = _record_exile(monkeypatch, tmp_path)
    g1 = make_game(seed=2)
    target = next(p for p in g1.players if meta.pkey(g1, p) == meta.pkey(g0, g0.players[0]))
    holder = next(p for p in g1.players if meta.pkey(g1, p) == meta.pkey(g0, g0.players[11]))
    assert "记得你" in meta.familiar_block(g1, target)  # 1号视角：12号记得你
    assert "你记得" in meta.familiar_block(g1, holder)  # 12号视角：你记得1号
def test_first_game_short_text(monkeypatch, tmp_path):
    """首局一行短文本（省 6 万 token/局）。"""
    monkeypatch.setattr(meta, "DATA", tmp_path / "meta.json")
    g = make_game(seed=1)
    assert meta.familiar_block(g, g.players[0]) == "（首局，暂无历史）"
def test_record_game_idempotent(monkeypatch, tmp_path):
    """B-02：record_game 幂等——同局对象二次调用不重复入账（eval/postgame/web 多路径安全）。"""
    monkeypatch.setattr(meta, "DATA", tmp_path / "meta.json")
    g = make_game()
    g.winner = "好人"
    meta.record_game(g)
    meta.record_game(g)
    assert meta._load()["games_total"] == 1
    assert g["meta_recorded"] is not None
def test_meta_replay_guard(monkeypatch, tmp_path):
    """B-02：存档重放（新对象同数据）不重复入账——局指纹滚动窗。"""
    monkeypatch.setattr(meta, "DATA", tmp_path / "meta.json")
    g0 = make_game(seed=1)
    g0.winner = "好人"
    meta.record_game(g0)
    g1 = make_game(seed=1)
    g1.winner = "好人"
    meta.record_game(g1)  # 新对象，同指纹
    assert meta._load()["games_total"] == 1
def test_c05_human_voter_no_grudge(monkeypatch, tmp_path):
    """C-05：人类投票者不入恩怨——人类无档案（pkey=None），不得产生 target=None 的错配偏置。"""
    monkeypatch.setattr(meta, "DATA", tmp_path / "meta.json")
    g0 = make_game(seed=1, human_seat=1)
    g0.winner = "好人"
    g0.votes.append({"day": 1, "kind": "放逐", "ballots": {1: 12, 2: 12}, "tally": "12号"})
    g0.deaths.append({"day": 1, "pid": 12, "cause": "放逐", "role": "狼人", "actor": None})
    meta.record_game(g0)
    prof_12 = meta._load()[meta.pkey(g0, g0.players[11])]
    targets = {x["target"] for x in prof_12.get("grudges", [])}
    assert None not in targets, "人类投票者不得进恩怨"
    assert meta.pkey(g0, g0.players[1]) in targets, "AI 投票者（2号）照记"
