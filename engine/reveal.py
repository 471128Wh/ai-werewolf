# -*- coding: utf-8 -*-
"""C22-08 揭示策略（v22.0-snap-007，P1）：神职"何时跳"由威胁度决定（被刀风险/被查杀/警徽流已断）。
契约（纯函数、零 LLM、不抛）：
- threat_score(g, seer, board) -> tuple[float, list[str]]：威胁度 0..1 与理由清单（被公开攻击×0.15；被报验为查杀×0.3；警徽流已断（有警徽流声明但警徽无人持有/非本人）×0.2；被做局目标（wolfplan.frame_target==本人）×0.2；上限 1.0）。
- should_reveal(score, persona) -> bool：≥REVEAL_THRESHOLD(0.6) 或 aggression≥0.7 且 ≥0.45。
- reveal_decision(g, seer, board) -> dict{score, reasons, reveal}：威胁度缺失（board 空）→ score 0 → reveal False（沿用旧逻辑＝不强制跳）。
消费：day 第13包（警上发言提示）/ prompts 第16包；默认不改变既有强制上警 T0 行为。"""
from __future__ import annotations
import config
from engine import board as B

REVEAL_THRESHOLD = 0.6
AGG_MIN = 0.7
AGG_THRESHOLD = 0.45


def threat_score(g, seer, board: dict) -> tuple:
    """威胁度。输入：g、神职、公共板；输出：(score, reasons)；不抛。"""
    reasons: list = []
    score = 0.0
    attackers = sorted(pid for pid, ts in (board.get("attacks") or {}).items() if seer.id in ts)
    if attackers:
        score += 0.15 * min(2, len(attackers))
        reasons.append(f"被{len(attackers)}人公开指认")
    if any(c["target"] == seer.id and c["result"] == "查杀" for c in board.get("checks") or []):
        score += 0.3
        reasons.append("被报验为查杀")
    if board.get("flows") and g.get("sheriff") != seer.id:
        score += 0.2
        reasons.append("警徽流已断（警徽不在手）")
    wp = g.get("wolf_plan") or {}
    if isinstance(wp, dict) and wp.get("frame_target") == seer.id:
        score += 0.2
        reasons.append("被狼队做局")
    return round(min(1.0, score), 2), reasons


def should_reveal(score: float, persona: dict) -> bool:
    """是否该跳。输入：威胁度、人设；输出：bool；不抛。"""
    try:
        a = float((persona or {}).get("aggression", 0.5))
    except (TypeError, ValueError):
        a = 0.5
    return score >= REVEAL_THRESHOLD or (a >= AGG_MIN and score >= AGG_THRESHOLD)


def reveal_decision(g, seer, board: dict | None = None) -> dict:
    """揭示决策（默认不接线；T0 强制上警不变）。"""
    b = board if board is not None else B.build(g)
    score, reasons = threat_score(g, seer, b)
    return {"score": score, "reasons": reasons, "reveal": should_reveal(score, g.personas.get(seer.id) or {})}
