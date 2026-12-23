# -*- coding: utf-8 -*-
"""骑士决斗与白狼王自爆（自 engine/exile.py 拆出）：_try_duel／_try_detonate／_detonate。投票流程（收票/计票/PK 发言/放逐收尾/投票理由核查）留 exile.py；全部名字经 engine.exile 门面转出。"""
import re
from collections import Counter
import config
from engine.types import Game, Player, by_id
from engine.state import alive, check_win
from engine import emotion, memory, ports, glog, schema, speech_rules, persona, learning, ledger, evidence, wolfplan, badgeflow
from engine import events as evt
from engine.parse import parse_seat, is_negated, negates, affirmed
from engine.records import Vote
from engine.day_speech import _idiot_speech


def _try_duel(g, comm, p) -> bool:
    """骑士决斗（全场一次）：决斗到狼→其立即出局、白天结束入夜；决斗到好人→骑士以死谢罪、白天继续。
    Z-61（v22 新立项）：原"决斗好人"分支为不可达段，覆盖批删除后误作"白天结束且骑士不死"——按规则卡修复。"""
    if p.role != "骑士" or g["duel_used"]:
        return False
    cands = [q.id for q in alive(g) if q.id != p.id]
    if not cands:
        return False
    if p.human:
        raw = comm.human_speech(f"骑士：是否发动决斗？回 决斗X号 或 不决斗（候选{cands}）") if comm else ""
    else:
        a = ports.ask_decide(g, p, "duel", extra_task=f"你是骑士，是否翻牌决斗一人（全场一次；决斗狼人→其立即出局并进入黑夜，决斗好人→你以死谢罪且白天继续）？候选{cands}。只回：决斗X号 或 不决斗。", temperature=0.3, max_tokens=20)
        raw = str(a.get("content") or "")
    m = re.search(r"决斗\s*(\d+)\s*号", raw)
    if not m or is_negated(raw, "决斗") or negates(raw, "决斗"):
        return False
    if int(m.group(1)) not in cands:
        return False
    t = int(m.group(1))
    g["duel_used"] = True
    target = by_id(g, t)
    if comm:
        comm.ui_log(f"⚔️ 骑士{p.id}号翻牌，决斗{t}号！", "evt")
    from engine import settle, badge
    if target.role in config.WOLF_ROLE_NAMES:
        settle.settle_chain(g, comm, [{"pid": t, "cause": "决斗", "lw": False, "actor": p.id}], scene="exile")
        if check_win(g):
            g["day_ended"] = True
            return True
        badge.badge_sweep(g, comm)
        g["day_ended"] = True  # 决斗成功：立即入夜
        return True
    settle.settle_chain(g, comm, [{"pid": p.id, "cause": "决斗", "lw" : False, "actor": t}], scene="exile")  # Z-61：骑士以死谢罪
    if check_win(g):
        g["day_ended"] = True
        return True
    badge.badge_sweep(g, comm)
    if comm:
        comm.ui_log(f"{t}号是好人——骑士{p.id}号以死谢罪，白天继续", "evt")
    return False


def _try_detonate(g: Game, comm, p: Player) -> bool:
    if p.role not in config.DETONATE_ROLES:
        return False
    if p.human:
        raw = comm.human_speech("狼人：是否自爆？回 自爆（白狼王可回 自爆带X号）或 不自爆：") if comm else ""
    else:
        a = ports.ask_decide(g, p, "detonate", extra_task="你是狼人，可以选择自爆。只回：自爆、白狼王带X号、或不自爆。", temperature=0.5, max_tokens=20)
        raw = str(a.get("content") or "")
    if is_negated(raw, "自爆") or "自爆" not in raw:
        return False
    take = None
    if p.role == "白狼王":
        m = re.search(r"带(?:走)?\s*(\d+)\s*号", raw)
        if m and not negates(raw, "带"):
            try:
                t = int(m.group(1))
                if t != p.id and by_id(g, t).alive:
                    take = t
            except KeyError:
                take = None
    _detonate(g, comm, p, take)
    return True


def _detonate(g: Game, comm, p: Player, take_target: int | None = None) -> None:
    from engine import settle, badge
    g["detonations_total"] += 1
    evt.emit(g, "detonate", p.id, take=take_target)  # S22-03
    if comm:
        comm.ui_log(f"💥 {p.id}号自爆！身份是：{p.role}", "evt")
    events = [{"pid": p.id, "cause": "自爆", "lw": False}]
    if p.role == "白狼王" and take_target and take_target != p.id:  # G-3（金丝雀锚点）
        if by_id(g, take_target).alive:
            events.append({"pid": take_target, "cause": "白狼王带走", "lw": False, "actor": p.id})
    settle.settle_chain(g, comm, events, scene="exile")
    if check_win(g):
        g["day_ended"] = True
        return
    if not settle.is_last_wolf(g, p.id) and p.role != "白狼王":
        if p.human:
            txt = comm.human_speech("你自爆了，30秒指刀遗言：") if comm else ""
        else:
            a = ports.ask_speech(g, p, "遗言")
            txt = str((a or {}).get("text") or "")
        if txt:
            g["speeches"].append({"day": g["day"], "pid": p.id, "text": txt, "tag": "遗言"})
            if comm:
                comm.ui_log(f"{p.id}号自爆遗言：{txt}", "ai")  # B-02
    badge.badge_sweep(g, comm)
    if g["election_state"] == "pending":  # N-9（金丝雀锚点）
        g["election_state"] = "interrupted"
        evt.emit(g, "election", None, to="interrupted")
        if comm:
            comm.ui_log("竞选中断：警徽保留，白天结束", "sys")
    elif g["election_state"] == "interrupted":
        g["election_state"] = "cancelled"
        g["sheriff_election_done"] = True
        evt.emit(g, "election", None, to="cancelled")
        if comm:
            comm.ui_log("竞选取消：警徽流失，本局无警长，白天结束", "sys")
    g["day_ended"] = True
