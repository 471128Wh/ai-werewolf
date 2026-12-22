# -*- coding: utf-8 -*-
"""C22-04 怀疑度与信念模型（v22.0-snap-007，P0）：Bayesian-ish 更新＋人设权重；Belief{about,claim,credence,evidence[],updated_day}；
决策给 top-3 菜单＋理由；LLM 可覆盖但需理由（无理由翻转下降）。
契约（纯函数、零 LLM、不抛；写回 g.beliefs 走 recall.BIAS_CEIL=7 尺度）：
- Belief 冻结类：credence∈[0,1]；to_scale(cap) 把 credence 映射到 g.beliefs 整数尺度。
- persona_weight(persona) -> float：aggression 越高更新步长越大（0.5–1.0）。
- update(credence, direction, strength, weight) -> float：credence += dir×strength×weight，clamp。
- decay(credence, days, rate) -> float。
- from_game(g, viewer) -> list[Belief]：从 g.beliefs/belief_reasons 读取（无证据→低 credence＝原值/尺度）。
- top_menu(g, viewer, k=3) -> list[Belief]：Top-3 可疑（credence 降序，>MENU_MIN 才入菜单）。
- menu(g, viewer) -> list[(target, scale, reason)]：决策提示用；menu_hit_rate(menu, voted) -> float（选票与 Top-3 重合率，scoring 第14包消费）。
- override(g, viewer, target, credence, reason) -> Belief|None：LLM 覆盖须附 ≥OVERRIDE_MIN 字理由，否则 None（无理由翻转不计）。
- render(beliefs) -> str：菜单渲染（prompts 第16包接线）。"""
from __future__ import annotations
from dataclasses import dataclass, replace
from engine import recall

BIAS_CEIL = recall.BIAS_CEIL  # 7：g.beliefs 尺度单源（M-06）
STEP_BASE = 0.15
MENU_MIN = 0.3
OVERRIDE_MIN = 4
DECAY_RATE = 0.9


@dataclass(frozen=True)
class Belief:
    about: int
    claim: str
    credence: float
    evidence: tuple
    updated_day: int
    reason: str = ""

    def to_scale(self, cap: int = BIAS_CEIL) -> int:
        return int(round(max(0.0, min(1.0, self.credence)) * cap))


def persona_weight(persona: dict) -> float:
    """人设权重：aggression∈[0,1] → 步长权重 0.5–1.0（缺省 0.75）。"""
    try:
        a = float((persona or {}).get("aggression", 0.5))
    except (TypeError, ValueError):
        a = 0.5
    return round(0.5 + 0.5 * max(0.0, min(1.0, a)), 2)


def update(credence: float, direction: int, strength: float, weight: float) -> float:
    """Bayesian-ish 更新（线性加性、clamp）。输入：先验、方向±1、强度、权重；输出：float∈[0,1]；不抛。"""
    return round(max(0.0, min(1.0, credence + direction * strength * weight)), 3)


def decay(credence: float, days: int, rate: float = DECAY_RATE) -> float:
    """按天衰减（rate**days）。"""
    return round(credence * (rate ** max(0, int(days))), 3)


def from_game(g, viewer) -> list:
    """从 g.beliefs（0..7 尺度）读出信念列表。"""
    reasons = g.belief_reasons.get(viewer.id, {})
    out = []
    for t, s in (g.beliefs.get(viewer.id) or {}).items():
        if not isinstance(t, int) or t == viewer.id:
            continue
        out.append(Belief(t, "是狼(先验)", s / BIAS_CEIL, (str(reasons.get(t, "")),), g["day"], str(reasons.get(t, ""))))
    return sorted(out, key=lambda b: -b.credence)


def top_menu(g, viewer, k: int = 3) -> list:
    """Top-3 可疑菜单（credence>MENU_MIN）。"""
    return [b for b in from_game(g, viewer) if b.credence > MENU_MIN][:k]


def menu(g, viewer) -> list:
    """决策提示用菜单：[(座位, 尺度分, 理由)]。"""
    return [(b.about, b.to_scale(), b.reason) for b in top_menu(g, viewer)]


def menu_hit_rate(menu_items: list, voted: list) -> float:
    """选票与 Top-3 重合率（voted 为该座位的放逐目标列表）。"""
    if not menu_items or not voted:
        return 0.5  # 缺数据中性分
    tops = {t for t, _, _ in menu_items}
    return round(sum(1 for v in voted if v in tops) / len(voted), 2)


def override(g, viewer, target: int, credence: float, reason: str = ""):
    """LLM 覆盖（须附理由）。输入：g/viewer/目标/credence/理由；输出：Belief 或 None（无理由不覆盖）；写回 g.beliefs。不抛。"""
    if not (isinstance(target, int) and 1 <= target <= 12 and target != viewer.id):
        return None
    if len(str(reason or "").strip()) < OVERRIDE_MIN:
        return None
    c = max(0.0, min(1.0, float(credence) / 10.0))  # C22-04：调用方按 0..10 量表给值
    b = Belief(target, "是狼(覆盖)", c, (str(reason)[:40],), g["day"], str(reason)[:40])
    cur = g.beliefs.setdefault(viewer.id, {})
    cur[target] = int(round(c * 10))  # 覆盖直接写量表值，不受菜单 0.7 封顶
    g.belief_reasons.setdefault(viewer.id, {})[target] = f"LLM 覆盖：{str(reason)[:40]}"
    return b


def render(beliefs: list, budget: int = 300) -> str:
    """菜单渲染。输入：Belief 列表；输出：str（≤budget 字符）；不抛。"""
    if not beliefs:
        return ""
    lines = [f"{b.about}号 {b.credence:.2f} {b.claim}" + (f"←{b.reason}" if b.reason else "") for b in beliefs]
    return "\n".join(lines)[:budget]
