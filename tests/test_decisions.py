# -*- coding: utf-8 -*-
"""决策层纯函数：判读入库校验 / 情绪标注 / 归一化（F-12：裸号输出"X号"）/ 终局印象白名单。
v21.0 snap-004：＋X-01 detonate 不吞目标；＋X-05 vote_intent 拒 bool、兼容 str。"""
import json
from util import make_game
from agents import decisions
from engine import meta
def test_store_read_accepts():
    g = make_game()
    ok = decisions.store_emotion_read( g, g.players[0], {"target": 3, "verdict": "疑似表演", "why": "x"})
    assert ok is True
    assert g["opponent_reads"][1][-1]["verdict"] == "疑似表演"
def test_store_read_rejects_invalid():
    g = make_game()
    assert decisions.store_emotion_read( g, g.players[0], {"target": 99, "verdict": "真情绪"}) is False
    assert decisions.store_emotion_read( g, g.players[0], {"target": 1, "verdict": "真情绪"}) is False  # 自己
def test_tag_emotion_public_shown_private_hidden():
    g = make_game()
    g["speeches"].append({"day": 1, "pid": 3, "text": "x", "tag": "发言"})
    decisions.tag_speech_emotion(g, 3, "愤怒")
    assert g["speeches"][-1]["emotion_shown"] == "愤怒"
def test_normalize_action():
    assert decisions._normalize_action({"action": "duel", "target": 8}) == "决斗8号"
    assert decisions._normalize_action({"action": "transfer", "target": 7}) == "移交7号"
    assert decisions._normalize_action({"action": "save", "target": None}) == "救"
    assert decisions._normalize_action({"action": "poison", "target": 6}) == "毒6号"
    assert decisions._normalize_action({"target": 9}) == "9号", "F-12：裸号必须带'号'"
def test_farewell_whitelist(tmp_path, monkeypatch):
    """终局印象白名单：幻觉名字被挡。"""
    monkeypatch.setattr(meta, "DATA", tmp_path / "m.json")
    meta.append_tells({"不存在的人": "x", "豆姐": "一句话定性"})
    data = meta._load()
    assert "不存在的人" not in data
    assert data["豆姐"]["tells"] == ["一句话定性"]
# ── v21.0 snap-004（X-01／X-05）──
def test_x01_normalize_detonate_keeps_target():
    """X-01（snap-004）：detonate 带 target → '自爆带X号'（不吞目标）；无 target → '自爆'。"""
    assert decisions._normalize_action({"action": "detonate", "target": 5}) == "自爆带5号"
    assert decisions._normalize_action({"action": "自爆"}) == "自爆"
def test_x05_vote_intent_bool_rejected_str_accepted():
    """X-05（snap-004）：vote_intent=true 拒收（原 True 经 isinstance(int) 被锚定为 1 号）；"5" 字符串兼容落库；越界拒收。"""
    g = make_game()
    p = g.players[0]
    decisions._parse_speech(json.dumps({"text": "x", "vote_intent": True}), g, p)
    assert g["vote_intent"] == {}
    decisions._parse_speech(json.dumps({"text": "y", "vote_intent": "5"}), g, p)
    assert g["vote_intent"][p.id] == 5
    g2 = make_game()
    decisions._parse_speech(json.dumps({"text": "z", "vote_intent": "13"}), g2, g2.players[0])
    assert g2["vote_intent"] == {}


# ── v22.1 大改批5：金丝雀补杀 ──
def test_emotion_read_cannot_target_self():
    """判读不能指向自己：target==本人拒收（False）且不写 opponent_reads；指向别人才入库。金丝雀补杀：判读可指向自己。"""
    from agents import decisions
    from util import make_game
    g = make_game(); p = g.players[0]
    assert decisions.store_emotion_read(g, p, {"target": p.id, "verdict": "真情绪", "why": "自查"}) is False
    assert g["opponent_reads"][p.id] == []
    q = next(x for x in g.players if x.id != p.id)
    assert decisions.store_emotion_read(g, p, {"target": q.id, "verdict": "真情绪", "why": "眼神"}) is True
