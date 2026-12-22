# -*- coding: utf-8 -*-
"""状态层：互不知晓 / 胜负判定（屠边＋无屠城，确定性构造）/ 固定座与轮换 / 人类无人设（F-05 11 号）/ 新键初始化（or True 空断言修正）。
v21.0 snap-004（D-06 接线口径）：固定座断言改经 config.seating.LOCKED——config.PERSONAS["seat_plan"] 已删（包 10 死配置清理），
座位与人设改由 seating.seat_persona → state.new_game 接线；本文件其余用例对 new_game 新签名（board_id/human_seat/rotation_seed）逐字不变。"""
import config
from util import make_game
from engine import state
from engine.types import by_id
def test_known_wolves_ignores_small():
    """互不知晓者不知道任何队友；队友名单也不含互不知晓者。"""
    for board, small_role in (("mech", "机械狼"), ("gargoyle", "石像鬼")):
        g = make_game(board, seed=1)
        small = next(p for p in g.players if p.role == small_role)
        assert state.known_wolves(g, small.id) == []
        regular = next(p for p in g.players if p.role == "狼人")
        assert small.id not in state.known_wolves(g, regular.id)
def test_good_wins_when_wolves_dead():
    g = make_game("classic", seed=1)
    for p in g.players:
        if p.role in config.WOLF_ROLE_NAMES:
            p.alive = False
    assert state.check_win(g) == "好人"
def test_no_slaughter_clause():
    """封板 D-19：无屠城条款——4 狼存活 vs 4 好人（2 神＋2 民）不得判狼胜（确定性构造，不依赖洗牌）。"""
    g = make_game("classic", seed=1)
    for p in g.players:
        p.alive = False
    wolves = [p for p in g.players if p.role == "狼人"][:4]
    gods = [p for p in g.players if p.role not in config.WOLF_ROLE_NAMES and p.role != "平民"][:2]
    vill = [p for p in g.players if p.role == "平民"][:2]
    for p in wolves + gods + vill:
        p.alive = True
    assert state.check_win(g) is None, "屠城条款复活"
def test_edge_win():
    """屠边：神职或平民一边全灭即狼胜（不管人数对比）。"""
    g = make_game("classic", seed=1)
    for p in g.players:
        if p.role not in config.WOLF_ROLE_NAMES and p.role != "平民":
            p.alive = False  # 神职全灭
    assert state.check_win(g) == "狼人"
def test_fixed_seats_stable():
    """D-06：锁定 7 席两局同座同人设——经 config.seating.LOCKED（seat_plan 已删）；卡与 slug 由 state.new_game 接线落 personas。"""
    from config import seating
    g1, g2 = make_game(seed=1), make_game(seed=2)
    for s in seating.LOCKED:
        assert g1.personas[s]["name"] == g2.personas[s]["name"], f"{s} 号锁定座两局人设必须一致"
        assert g1.personas[s]["slug"] == seating.LOCKED[s], f"{s} 号 slug 必须来自 seating.LOCKED"
def test_human_default_seat_11_no_persona():
    """F-05：人类默认 11 号，无人设。"""
    assert config.HUMAN_SEAT == 11
    g = state.new_game(rotation_seed=1)  # 默认 human_seat
    assert g.personas[11] is None and by_id(g, 11).human is True
    assert g.personas[1] is not None, "1 号位不再被人类占用"
def test_human_no_persona_explicit():
    g = make_game(seed=1, human_seat=11)
    assert g.personas[11] is None
def test_wolf_strategy_and_jumper_init():
    """E10b：狼队策略/预设悍跳位/句式计数初始化（or True 空断言已修）。"""
    g = make_game("classic", seed=3)
    assert g["wolf_strategy"] in [s["name"] for s in config.WOLF_STRATEGIES]
    j = g["wolf_jumper"]
    assert j is not None
    jp = by_id(g, j)
    assert jp.role in config.WOLF_TEAM_ROLES and not jp.human, \
        "预设悍跳位必须是 AI 知情狼"
    assert g["phrase_counts"] == {}
