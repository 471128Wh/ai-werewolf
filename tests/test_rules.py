# -*- coding: utf-8 -*-
"""规则层（互不知晓 / 刀口 / 黑板边界 / 护栏 / 归票锚定 / 新键登记 / 裁决2 夜间顺序 / D-01/D-02 接线源码 / A-02 死分支 / C-01 黑板与同板变量）。
v22.0-snap-007（Z-24 脆弱测试重验）：源码 grep/inspect 断言改行为与 AST——test_wolf_round 改夜聊参与者行为核（金丝雀"机械狼参与夜间协商"仍可击杀）；
test_a02 改 AST 名字/常量扫描。保留的源码断言清单（R22-03）：信息边界 grep（test_boundary/test_observe）、金丝雀锚点核（vote_intent_anchor）、
结构核（test_structure）——均为"源码即契约"项。"""
import ast
import pathlib
from util import make_game
from agents import prompts
from engine import night, day, ports
from engine.types import STATE_KEYS
import config
ROOT = pathlib.Path(__file__).resolve().parents[1]
def test_wolf_round_actors_exclude_small_wolves():
    """（Z-24：行为断言）机械狼/石像鬼不参与夜间协商——夜聊记录与刀 by 名单均不含互不知晓者。"""
    for board, small_role in (("mech", "机械狼"), ("gargoyle", "石像鬼")):
        g = make_game(board)
        small = next(p for p in g.players if p.role == small_role)
        ports.get().raw["wolf_chat"] = f"刀{night._knife_candidates(g)[0]}号|画像"
        g["day"] = 1
        night._wolf_round(g, None)
        assert small.id not in {e["pid"] for e in g["wolf_channel"]}, f"{board} 互不知晓者不得参与夜聊"
        assert all(small.id not in (e.get("by") or []) for e in g["night_log"] if e["kind"] == "刀")
def test_knife_candidates_exclude_team_keep_small():
    for board, small_role in (("mech", "机械狼"), ("gargoyle", "石像鬼")):
        g = make_game(board)
        cands = night._knife_candidates(g)
        small = next(p for p in g.players if p.role == small_role)
        wolf = next(p for p in g.players if p.role == "狼人")
        assert small.id in cands and wolf.id not in cands
def test_small_wolf_no_blackboard():
    for board, small_role in (("mech", "机械狼"), ("gargoyle", "石像鬼")):
        g = make_game(board)
        small = next(p for p in g.players if p.role == small_role)
        wolf = next(p for p in g.players if p.role == "狼人")
        g["wolf_channel"] = [{"day": 1, "pid": wolf.id, "text": "今晚刀7号"}]
        assert "刀7号" not in prompts.private_info(g, small)
        assert "刀7号" in prompts.private_info(g, wolf)
def test_vote_guard_strips_grudges_and_needs_evidence(fake_env):
    """护栏有牙齿：旧怨不是证据；重答仍无证据 → 违规计数。"""
    g = make_game()
    v = g.players[0]
    fake_env.raw["vote_reason"] = "他还是老样子"  # 重答仍无证据
    assert not day._check_vote_reason(g, v, "旧怨，我记恨他，投他")
    assert g["eval_meta"]["vote_violations"] >= 1
    assert day._check_vote_reason(g, v, "他发言矛盾，我投他")  # 直接有证据
def test_vote_intent_anchor():
    """归票锚定行在位（拆分后位于 _collect_ballots；行为路径经 _vote_round，见 test_boards 系）。"""
    src = (ROOT / "engine" / "exile.py").read_text(encoding="utf-8") # 结构分层：_collect_ballots 在 exile
    assert "if intent and intent in cands and intent != tgt:" in src
def test_new_state_keys_registered():
    for k in ("wolf_plan", "knife_second", "dreamer", "mech_learned", "duel_used", "sheriff_call", "feared_tonight", "knife_results", "wolf_strategy", "wolf_jumper", "phrase_counts", "day_ended", "election_state", "election_runners", "meta_recorded"):
        assert k in STATE_KEYS
def test_night_order_seer_before_witch_seven_boards():
    """裁决 2（封板 v2.4）：其他 7 板预言家先于女巫。"""
    for bid, b in config.BOARDS.items():
        if bid == "dream":
            continue
        order = b["night_order"]
        if "witch" in order and "seer" in order:
            assert order.index("seer") < order.index("witch"), f"板{bid}预言家必须先于女巫"
def test_night_order_dream_board_exception():
    """裁决 2：板 6（摄梦人狼王）例外——女巫先于预言家。"""
    order = config.BOARDS["dream"]["night_order"]
    assert order.index("witch") < order.index("seer")
    assert order[0] == "dream"
def test_white_knight_guard_before_knife():
    """N-1：白狼王骑士板守卫必须在狼刀前。"""
    order = config.BOARDS["white_knight"]["night_order"]
    assert order.index("guard") < order.index("wolf_knife")
def test_gargoyle_board_has_gravekeeper():
    """G-1/G-6：石像鬼守墓人板含守墓人夜间验尸。"""
    assert "gravekeeper" in config.BOARDS["gargoyle"]["night_order"]
def test_d01_d02_emotion_wiring_source():
    """D-01/D-02：情绪接线行在位（发言攻击＋票型结果；拆分后分别位于 _speech_round／_tally_and_record）。"""
    src = (ROOT / "engine" / "day.py").read_text(encoding="utf-8")
    assert "emotion.on_speech_attacks(g, p.id, txt)" in src
    assert "emotion.on_vote_result(g, weights," in (ROOT / "engine" / "exile.py").read_text(encoding="utf-8") # 结构分层：_tally_and_record 在 exile
def test_a02_no_dead_feared_branches():
    """A-02（G-10）：与梦魇不同板角色的行动函数不得引用 feared_tonight（Z-24：inspect 源码改 AST 名字/常量扫描）。"""
    tree = ast.parse((ROOT / "engine" / "night_actions.py").read_text(encoding="utf-8")) # 结构分层：行动函数在 night_actions
    fns = {n.name: n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
    for name in ("_gravekeeper_action", "_gargoyle_action", "_dream_action", "_medium_action"):
        names = {n.id for n in ast.walk(fns[name]) if isinstance(n, ast.Name)} \
            | {n.attr for n in ast.walk(fns[name]) if isinstance(n, ast.Attribute)} \
            | {n.value for n in ast.walk(fns[name]) if isinstance(n, ast.Constant) and isinstance(n.value, str)}
        assert "feared_tonight" not in names, name
