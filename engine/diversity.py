# -*- coding: utf-8 -*-
"""D22-09 多样性工程（v22.0-snap-007，P1）：防趋同——只改风格参数不改人格。
契约（纯函数、零 LLM、不抛）：
- IDENTITY_FIELDS 身份锚：演化永不触碰；MUTABLE_FIELDS 可改（受上限）。
- distance(a, b) -> float：StyleVector.vec 余弦距离（0 相同–2 相反）；diversity_index(vs) -> 平均两两距离（0..1 口径：除以 2）。
- too_close(vs, floor=STYLE_FLOOR) -> [(i, j)]：风格距离低于下限 → 告警＋探索任务。
- novelty_score(history, current, window=3) -> 0..1：连续 N 局雷同 → 低分（自评扣分）；novelty_penalty 同口径负分。
- counter_consensus_keep(personas, k=2) -> [pid]：保留 1–2 个反共识人设（aggression 极值且互异）。
- COUNTER_MATRIX 流派相克（评估用）；counter_of(style) -> 相克打法。
- exploration_epsilon(profile) -> ε：探索预算（LearningProfile.exploration＋基线）。
- convergence_alert(vs, floor) -> bool；monitoring_report(vs, names) -> dict（接 W22-05/N22-07）。
- learning_source_split(lessons, owner) -> {self, others}：学习源分流（自己的教训 vs 文化教训）。"""
from __future__ import annotations
import math
IDENTITY_FIELDS = ("core_identity", "personality_core", "soul_traits", "appearance")  # 身份锚（与 agents/persona 同源声明）
MUTABLE_FIELDS = ("aggression", "opening_example")
STYLE_FLOOR = 0.15
CONVERGENCE_FLOOR = 0.25
NOVELTY_WINDOW = 3
EPSILON = 0.1
COUNTER_MATRIX: dict = {"悍跳": "倒钩", "倒钩": "冲锋", "冲锋": "深水", "深水": "悍跳", "跟票": "悍跳"}
def distance(a, b) -> float:
    va, vb = a.vec(), b.vec()
    num = sum(x * y for x, y in zip(va, vb))
    da = math.sqrt(sum(x * x for x in va)) or 1.0
    db = math.sqrt(sum(x * x for x in vb)) or 1.0
    return 1.0 - num / (da * db)
def diversity_index(vs: list) -> float:
    """平均两两距离（归一到 0..1）。"""
    n = len(vs)
    if n < 2:
        return 0.0
    pairs = [distance(vs[i], vs[j]) for i in range(n) for j in range(i + 1, n)]
    return round(sum(pairs) / len(pairs) / 2.0, 3)
def too_close(vs: list, floor: float = STYLE_FLOOR) -> list:
    """风格距离低于下限的对（告警＋探索任务）。"""
    return [(i, j) for i in range(len(vs)) for j in range(i + 1, len(vs)) if distance(vs[i], vs[j]) < floor]
def novelty_score(history: list, current: str, window: int = NOVELTY_WINDOW) -> float:
    """近 window 局同打法重复越多越低；全不重复＝1.0。"""
    recent = [str(x) for x in (history or [])[-window:]]
    if not recent:
        return 1.0
    return round(1.0 - recent.count(str(current)) / len(recent), 3)
def novelty_penalty(history: list, current: str, window: int = NOVELTY_WINDOW) -> float:
    """新颖奖励的自评扣分：连续 N 局雷同 → 负分（供 scoring novelty 维消费）。"""
    return round(novelty_score(history, current, window) - 1.0, 3)
def counter_consensus_keep(personas: dict, k: int = 2) -> list:
    """保留 1–2 个反共识人设：aggression 最极端且互异（最高与最低各一）。"""
    items = [(pid, float((per or {}).get("aggression", 0.5))) for pid, per in personas.items() if per]
    if not items:
        return []
    hi = max(items, key=lambda t: t[1])
    lo = min(items, key=lambda t: t[1])
    out = [hi[0]]
    if lo[0] != hi[0] and k >= 2:
        out.append(lo[0])
    return out
def counter_of(style: str) -> str:
    """流派相克矩阵查询（评估用；未知打法→""）。"""
    return COUNTER_MATRIX.get(str(style or ""), "")
def exploration_epsilon(profile, base: float = EPSILON) -> float:
    """探索预算 ε：基线＋学习画像 exploration（clamp 0..0.5）。"""
    e = float(getattr(profile, "exploration", 0.1) or 0.1)
    return round(min(0.5, max(0.0, base + e)), 3)
def convergence_alert(vs: list, floor: float = CONVERGENCE_FLOOR) -> bool:
    """多样性指数低于下限 → 收敛告警。"""
    return len(vs) >= 2 and diversity_index(vs) < floor
def monitoring_report(vs: list, names: list | None = None) -> dict:
    """监测报告（接 W22-05 私密面板与 N22-07 成本/多样性仪表）。"""
    idx = diversity_index(vs)
    close = too_close(vs)
    return {"diversity_index": idx, "pairs_too_close": [(names[i] if names and i < len(names) else i, names[j] if names and j < len(names) else j) for i, j in close], "converged": idx < CONVERGENCE_FLOOR, "floor": STYLE_FLOOR}
def learning_source_split(lessons: list, owner: str) -> dict:
    """学习源分流：自己的教训 vs 文化/他人教训（防照搬他人结论）。"""
    own = [x for x in lessons if getattr(x, "owner", "") == owner]
    others = [x for x in lessons if getattr(x, "owner", "") != owner and getattr(x, "status", "") == "validated"]
    return {"self": own, "others": others}
