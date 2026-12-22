# -*- coding: utf-8 -*-
"""警徽测试（五类触发＋白痴翻牌强制决策＋女巫不可自救源码断言＋T0 硬约束＋竞选状态机 done）。
v21.0 收口批 1d-11：追加 P-02 否定三例（不上/不退/不决斗）、B-65 AI 投票解析失败计违规、
B-76 全员上警无 PK 发言、P-04 fake'不自爆'不爆＋smoke.run_boards 8 板各走到投票。"""
import pathlib
from util import make_game
from engine import badge, day
import config
ROOT = pathlib.Path(__file__).resolve().parents[1]
def _game(board="classic", seed=1):
    return make_game(board, seed)
def _role(g, role):
    return next((p for p in g.players if p.role == role), None)
def test_tally_sheriff_1_5():
    g = _game()
    sheriff = g.players[0]
    g["sheriff"] = sheriff.id
    w = day._tally(g, {sheriff.id: 5, 2: 5, 3: 6})
    assert w[5] == 2.5 and w[6] == 1.0
def test_badge_transfer_on_death(fake_env):
    g = _game()
    fake_env.raw["badge"] = "移交8号"
    holder = g.players[4]
    g["sheriff"] = holder.id
    holder.alive = False
    d = {"day": 1, "pid": holder.id, "cause": "夜刀", "role": holder.role}
    g.deaths.append(d)
    badge.badge_sweep(g, None)
    assert d["badge"]["decision"] == "移交" and g["sheriff"] == 8
def test_badge_tear_on_death():
    g = _game()
    holder = g.players[4]
    g["sheriff"] = holder.id
    holder.alive = False
    g.deaths.append({"day": 1, "pid": holder.id, "cause": "放逐", "role": holder.role})
    badge.badge_sweep(g, None)
    assert g["sheriff"] is None  # 撕徽
def test_flip_idiot_loses_badge_decision():
    """封板：白痴翻牌必须移交或撕毁警徽。"""
    g = make_game("idiot")
    idiot = _role(g, "白痴")
    g["sheriff"] = idiot.id
    idiot.flags["flipped"] = True
    badge.badge_flip(g, None, idiot)
    assert g["sheriff"] is None  # FakeDecider 撕徽 → 警徽流失
def test_witch_cannot_self_save_source():
    src = (ROOT / "engine" / "night.py").read_text(encoding="utf-8")
    assert "knife != witch.id" in src, "封板判定1：女巫全程不可自救"
def test_election_flag_and_forced_run():
    g = _game()
    assert g["sheriff_election_done"] is False
    day._sheriff_election(g, None)
    seer = _role(g, "预言家")
    runners = next(v for v in g.votes if v["kind"] == "上警")["runners"]
    assert seer.id in runners, "T0 硬约束：预言家必须上警"
    assert g["sheriff_election_done"] is True
    assert g["election_state"] == "done", "A-01：竞选正常完成置 done"
# ── v21.0 收口批 1d-11 ──
def test_p02_bu_shang_not_run(fake_env):
    """P-02（B-17）：'不上'不再上警——仅 T0 预言家/通灵师上警。"""
    g = _game()
    fake_env.raw["election"] = "不上"
    day._election_runup(g, None)
    seer = _role(g, "预言家")
    assert g["election_runners"] == [seer.id]
def test_p02_bu_tui_stays(fake_env):
    """P-02（B-17）：'不退'不再退水——非神职候选人留选。"""
    g = _game()
    wolf = next(p for p in g.players if p.role == "狼人")
    fake_env.raw["withdraw"] = "不退"
    assert day._election_withdraw(g, None, [wolf.id]) == [wolf.id]
def test_p02_bu_juedou_no_duel(fake_env):
    """P-02：'不决斗X号'不触发决斗——无决斗记录、duel_used 不置位。"""
    g = make_game("white_knight")
    knight = _role(g, "骑士")
    tgt = next(q.id for q in g.players if q.alive and q.id != knight.id)
    fake_env.raw["duel"] = f"不决斗{tgt}号"
    assert day._try_duel(g, None, knight) is False
    assert g["duel_used"] is False
    assert not any(d["cause"] == "决斗" for d in g.deaths)
def test_b65_ai_parse_failure_counts(fake_env):
    """B-65：AI 投票解析失败（'弃票'）计违规——vote_violations ≥ 1 且无放逐票记录。"""
    g = _game()
    day._vote_round(g, None)
    assert g["eval_meta"]["vote_violations"] >= 1
    assert not any(v.get("kind") == "放逐" for v in g.votes)
def test_b76_all_runners_no_pk_speech(fake_env):
    """B-76：全员上警（无投票人）→ 竞选直接终结、无 PK 发言、本局无警长、不崩。"""
    g = _game()
    fake_env.raw["election"] = "上"
    day._sheriff_election(g, None)
    assert g["sheriff_election_done"] is True and g["election_state"] == "done"
    assert g["sheriff"] is None
    assert not any(s.get("tag") == "警长PK" for s in g["speeches"])
def test_p04_fake_not_detonate_negated():
    """P-04/B-16：'不自爆'经 is_negated(raw, '自爆') 判否定——不引爆。"""
    from engine.parse import is_negated
    assert is_negated("不自爆", "自爆") is True
    g = _game()
    wolf = next(p for p in g.players if p.role == "狼人")
    assert day._try_detonate(g, None, wolf) is False
def test_p04_smoke_run_boards_reaches_vote():
    """P-04：smoke.run_boards 8 板各至少一次走到放逐投票（断言在函数内，返回 8 即成立）。"""
    import scripts.smoke as smoke
    from engine import ports
    ports.install_fake(smoke.FakeDecider())
    n = smoke.run_boards()
    assert n == len(config.BOARDS)
