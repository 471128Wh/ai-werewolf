# -*- coding: utf-8 -*-
"""无源件补写（v3.15 M-03）｜契约来源：消费方 day.py（badge_sweep／badge_flip）＋测试（test_badge 6+ 例）。
警徽：持有者出局→移交 `移交X号`／撕徽，写 d["badge"]={"decision","target"}；白痴翻牌→强制移交或撕毁（badge_flip）。
v22.0-snap-007（阶段 4）：S22-03 警徽处置经 events.emit（kind "badge"）；X22-02 badge 法官台词进人类提示。"""
from __future__ import annotations
import re
from engine.types import by_id
from engine import ports, events, speech_rules
from engine.parse import is_negated, negates
def _decide(g, comm, p, prompt) -> tuple:
    """警徽处置决策。输入：g、comm、持有者、提示；输出：(decision, target)；不抛。"""
    judge = speech_rules.judge_line("badge")  # X22-02：法官台词
    if p.human:
        raw = comm.human_speech(f"{judge}{prompt}回：移交X号 或 撕徽：") if comm else "撕徽"
    else:
        a = ports.ask_decide(g, p, "badge", extra_task=prompt + "只回：移交X号 或 撕徽。", temperature=0.3, max_tokens=20)
        raw = str((a or {}).get("content") or "")
    m = re.search(r"移交\s*(\d+)\s*号", raw)
    if m and not (is_negated(raw, "移交") or negates(raw, "移交")):
        t = int(m.group(1))
        if t != p.id and by_id(g, t).alive:
            return "移交", t
    return "撕徽", None
def badge_sweep(g, comm) -> None:
    """警徽结算：持有者已出局→移交／撕徽（每个死亡记录只决策一次）。输入：g、comm；输出：None；不抛。"""
    holder = g.get("sheriff")
    if holder is None:
        return
    p = by_id(g, holder)
    if p.alive:
        return
    d = next((x for x in g.deaths if x["pid"] == holder), None)
    if d is None or d.get("badge") is not None:
        return
    decision, target = _decide(g, comm, p, f"你是警长（{holder}号）且已出局，警徽处置：")
    d["badge"] = {"decision": decision, "target": target}
    g["sheriff"] = target if decision == "移交" else None
    g["sheriff_flow"].append({"from": holder, "to": target})
    events.emit(g, "badge", holder, decision=decision, target=target)  # S22-03
    if comm:
        comm.ui_log(f"👑 警徽{'移交' + str(target) + '号' if decision == '移交' else '撕毁'}", "evt")
def badge_flip(g, comm, p) -> None:
    """白痴翻牌：若持徽，必须移交或撕毁（封板：翻牌即失去警徽）。"""
    if g.get("sheriff") != p.id:
        return
    decision, target = _decide(g, comm, p, "你翻牌了，警徽处置：")
    g["sheriff"] = target if decision == "移交" else None
    g["sheriff_flow"].append({"from": p.id, "to": target, "flip": True})
    events.emit(g, "badge", p.id, decision=decision, target=target, flip=True)  # S22-03
    if comm:
        comm.ui_log(f"👑 白痴翻牌，警徽{'移交' + str(target) + '号' if decision == '移交' else '撕毁'}", "evt")
