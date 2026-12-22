# -*- coding: utf-8 -*-
"""情绪边界：互不知晓者（机械狼/石像鬼）之死不许惊动队友——双向保护（夜死＋放逐）。
v1.2：＋V-02 越界座位号忽略（13/0/99 号不崩不改情绪）。
v21.0 收口批 1d-11（1d-09·B-58）：当选自信／落选不服／无 losers 不变与自身在 losers 内跳过。
v21.0 snap-004：＋X-03 好人夜死全体警惕（含狼，与身份无关）；顺手修 13：test_v02 或断言改按身份分支强断言。"""
import config
from util import make_game
from engine import emotion
from engine.types import by_id
def test_small_wolf_death_does_not_leak():
    """互不知晓者死了，队友不许有反应——他们不知道他是谁。"""
    for board in ("mech", "gargoyle"):
        g = make_game(board, seed=1)
        small = next(p for p in g.players if p.role in ("机械狼", "石像鬼"))
        teammates = [p for p in g.players if p.role in ("狼人", "白狼王", "狼王", "梦魇")]
        for w in teammates:
            g["emotions"][w.id]["mood"] = "平静"
        emotion.on_night_deaths(g, [small])
        assert all(g["emotions"][w.id]["mood"] == "平静" for w in teammates), \
            "互不知晓者之死不许惊动队友——他们不知道他是谁"
def test_regular_wolf_death_makes_team_anxious():
    g = make_game("mech", seed=1)
    regular = [p for p in g.players if p.role == "狼人"]
    emotion.on_night_deaths(g, [regular[0]])
    assert g["emotions"][regular[1].id]["mood"] == "焦虑"
def test_exile_small_wolf_no_leak():
    """互不知晓者被放逐也不许惊动队友（on_exile 双向）。"""
    for board in ("mech", "gargoyle"):
        g = make_game(board, seed=1)
        small = next(p for p in g.players if p.role in ("机械狼", "石像鬼"))
        teammates = [p for p in g.players if p.role in ("狼人", "白狼王", "狼王", "梦魇")]
        for w in teammates:
            g["emotions"][w.id]["mood"] = "平静"
        emotion.on_exile(g, small, [1, 2, 3])
        assert all(g["emotions"][w.id]["mood"] == "平静" for w in teammates)
def test_exile_regular_wolf_team_anxious():
    g = make_game("mech", seed=1)
    regular = [p for p in g.players if p.role == "狼人"]
    emotion.on_exile(g, regular[0], [1, 2, 3])
    assert g["emotions"][regular[1].id]["mood"] == "焦虑"
def test_decay_to_calm():
    g = make_game()
    emotion.set_mood(g, 3, "愤怒", "测试", 1)
    emotion.decay(g)
    assert g["emotions"][3]["mood"] == "平静"
def test_v02_out_of_range_targets_ignored():
    """V-02（顺手修 13：强断言）：越界座位忽略——99/0/13 号不改情绪；合法座位 12 按身份分支（狼→警惕／好人→愤怒）；发言者不受影响。"""
    g = make_game()
    emotion.on_speech_attacks(g, 1, "99号是狼，0号是狼，13号是狼，12号是狼")
    for q in g.players:
        if q.id != 12:
            assert g["emotions"][q.id]["mood"] == "平静", f"{q.id}号越界/自身不得改情绪"
    m12 = g["emotions"][12]["mood"]
    assert m12 == ("警惕" if by_id(g, 12).role in config.WOLF_ROLE_NAMES else "愤怒"), "12 号按身份分支反应"
# ── v21.0 收口批 1d-11（1d-09·B-58）──
def test_b58_winner_confident():
    """B-58（正例）：当选者写'自信'。"""
    g = make_game()
    emotion.on_sheriff_elected(g, 3)
    assert g["emotions"][3]["mood"] == "自信"
def test_b58_loser_gets_bufen():
    """B-58（正例）：落选者写'不服'——docstring'落选→不服'与实现一致。"""
    g = make_game()
    emotion.on_sheriff_elected(g, 3, [4, 5])
    assert g["emotions"][3]["mood"] == "自信"
    assert g["emotions"][4]["mood"] == "不服" and g["emotions"][5]["mood"] == "不服"
def test_b58_no_losers_unchanged_and_self_in_losers_ignored():
    """B-58（反例/边界）：无 losers 不改他人；losers 含当选者自身时跳过自身。"""
    g = make_game()
    emotion.on_sheriff_elected(g, 3)
    assert g["emotions"][4]["mood"] == "平静"
    emotion.on_sheriff_elected(g, 6, [6, 7])
    assert g["emotions"][6]["mood"] == "自信" and g["emotions"][7]["mood"] == "不服"
# ── v21.0 snap-004（X-03）──
def test_x03_night_death_vigilant_all_alive():
    """X-03（snap-004）：好人夜死——所有存活者（含狼）警惕，与身份无关；（反例）互不知晓者死仍不惊动任何人。"""
    g = make_game("mech", seed=1)
    good = next(p for p in g.players if p.role == "村民")
    good.alive = False
    emotion.on_night_deaths(g, [good])
    assert all(g["emotions"][q.id]["mood"] == "警惕" for q in g.players if q.alive)
    g2 = make_game("mech", seed=1)
    small = next(p for p in g2.players if p.role == "机械狼")
    small.alive = False
    emotion.on_night_deaths(g2, [small])
    assert all(g2["emotions"][q.id]["mood"] == "平静" for q in g2.players if q.alive)
