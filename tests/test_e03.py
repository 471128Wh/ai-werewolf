# -*- coding: utf-8 -*-
"""E-03 学习闭环：跨局提示（首局不学／最弱最强维可读／速度控制缓存／失误库回流）；战术提炼（样本门槛／成功率最高）；
失误库吸收（同相位去重）；对手建模与投票权重值（基线／加分／clamp）；familiar_block 接线（复盘反馈进私密信息）；A-06 sink 口径。
v22.0-snap-007（Z-12）：familiar_block 读盘口径——测试内设置画像后 DB.save(db) 再读（不改签名）。"""
import pytest
from util import make_game
from engine import learning, database as DB, meta, schema, ports


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setattr(DB, "DB_PATH", tmp_path / "database.json")
    learning._note_cache.clear()
    return DB.load()


def _prof(games=5, **kw):
    p = {"games": games, "wins": 2, "roles": ["村民"], "dims": {"logic": 40.0, "speech": 80.0}}
    p.update(kw)
    return p


def test_e03_cross_game_note_and_speed_control(db):
    """（边界）无档案→""；（边界）1 局不学；（正例）最弱/最强维可读；（正例）3 局窗口内复用缓存不逐局抖动。"""
    assert learning.cross_game_note(db, "豆姐") == ""
    db["profiles"]["豆姐"] = _prof(games=1)
    assert learning.cross_game_note(db, "豆姐") == ""
    db["profiles"]["豆姐"] = _prof(games=4)
    note = learning.cross_game_note(db, "豆姐")
    assert "logic" in note and "speech" in note
    db["profiles"]["豆姐"]["dims"]["logic"] = 90.0
    assert learning.cross_game_note(db, "豆姐") == note, "同一 3 局窗口内复用缓存"
    db["profiles"]["豆姐"]["games"] = 7
    note2 = learning.cross_game_note(db, "豆姐")
    assert note2 != note and "90" in note2, "满 3 局重算"


def test_e03_tactic_hints(db):
    """（反例）无数据/样本 <2 → []；（正例）成功率最高者入选。"""
    assert learning.tactic_hints({}) == []
    assert learning.tactic_hints({"tactics": {"悍跳": {"n": 1, "ok": 1}}}) == []
    h = learning.tactic_hints({"tactics": {"悍跳": {"n": 4, "ok": 3}, "深水": {"n": 2, "ok": 0}}})
    assert h and "悍跳" in h[0]


def test_e03_errors_feed_note(db):
    """（正例）失误库条目回流到跨局提示。"""
    db["profiles"]["豆姐"] = _prof(games=3)
    DB.add_error(db, "豆姐", "格式未达标", "vote相位：弃票")
    assert "格式未达标" in learning.cross_game_note(db, "豆姐")


def test_e03_absorb_game_errors(db):
    """（正例）schema_reject 事件按人设名入失误库；（边界）同相位重复只记一次。"""
    g = make_game("classic", seed=1)
    wolf = next(p for p in g.players if p.role == "狼人")
    schema.reject(g, "seer", wolf.id, "99号", "目标未解析")
    schema.reject(g, "seer", wolf.id, "99号", "目标未解析")
    learning.absorb_game_errors(db, g)
    errs = DB.errors_of(db, (g.personas[wolf.id] or {}).get("name"))
    assert len(errs) == 1 and errs[0]["kind"] == "格式未达标"


def test_e03_vote_weights_and_opponent_model(db):
    """（边界）无判读→基线 0.5；（正例）倒钩嫌疑判读 +0.15；（边界）clamp 1.0；（正例）对手建模聚合；（反例）无判读→""。"""
    g = make_game("classic", seed=1)
    p = g.players[0]
    assert all(v == 0.5 for v in learning.vote_weights(g, p).values())
    g["opponent_reads"][p.id] = [{"target": 5, "verdict": "倒钩嫌疑", "why": "x", "day": 1}]
    w1 = learning.vote_weights(g, p)
    assert w1[5] == 0.65 and w1[6] == 0.5
    for _ in range(10):
        g["opponent_reads"][p.id].append({"target": 5, "verdict": "倒钩嫌疑", "why": "x", "day": 1})
    assert learning.vote_weights(g, p)[5] == 1.0
    assert "5号" in learning.opponent_model(g, p)
    assert learning.opponent_model(g, g.players[1]) == ""


def test_e03_familiar_block_wires_learning(db, monkeypatch, tmp_path):
    """（正例）familiar_block 含【复盘反馈】；（边界）本局无违规时无【本局复盘提醒】；（正例）有事件时出现提醒。
    v22（Z-12）：familiar_block 内部读盘——测试内 DB.save(db) 后再读（不改签名）。"""
    monkeypatch.setattr(meta, "DATA", tmp_path / "meta.json")
    meta.save({"games_total": 1})
    db["profiles"]["豆姐"] = _prof(games=3)
    DB.save(db)  # Z-12：落盘后 familiar_block 经 database.load() 可见
    g = make_game("classic", seed=1)
    me = next(p for p in g.players if (g.personas[p.id] or {}).get("name") == "豆姐")
    text = meta.familiar_block(g, me)
    assert "复盘反馈" in text and "本局复盘提醒" not in text
    schema.reject(g, "vote", me.id, "弃票", "格式不合法")
    assert "1次输出格式未达标" in meta.familiar_block(g, me)


def test_a06_review_sink_port():
    """A-06：sink 经 ports 注入可取；reset 清空。"""
    sink = lambda a, r: None  # noqa: E731
    ports.install_review(None, None, sink)
    assert ports.review_sink() is sink
    ports.reset()
    assert ports.review_sink() is None
