# -*- coding: utf-8 -*-
"""C22-05 正反逻辑读法内核（v22.0-snap-007，F-L1~L4，P0）：engine/logic.py 纯函数。
契约（纯函数、零 LLM、不抛）：
- Reading 冻结类：{target, action, logic 正/反/反反, depth, dir, weight, evidence[], reason}。
- RULES：L1 跳神无验／被查杀／被金水／票型矛盾（depth 1）；L2 反读·做局（depth 2）；L3 反反·将计就计（depth 3）。
- depth_pref(persona, profile) -> int：画像 logic≥80→3／≥60→2／否则 1（新手）。
- weight_of(rule, pref)：depth≥2 且新手(pref<2) → 0（novice_no_reverse）；depth≥3 → min(base,0.15)×pref/3（反反 ≤0.15×depth_pref）。
- wolf_score(readings) = tanh(Σ dir×weight)。
- generate(g, viewer, target, board, ledger=None, prefs=None) -> list[Reading]：只对目标生成（每人 ≤2 条正/反）；perfect_claim_reverse：被查杀者若自称完美身份则反读权重上调。
- both_sides_penalty(readings) -> float：同一目标正反皆≥0.3（"两边都说"）→ 1（logic_quality 归零）。
- logic_quality(readings) -> float：证据在场占比×(1−both_sides_penalty)。
- render_table(readings, budget=400, top=3) -> str：读法表（Top3，prompts 第16包接线）；read_action(target, readings) -> str（"read" 动作给 decisions）。
- consistency(readings) -> bool：同目标 dir×weight 符号一致（反反与正读同号才算一致）。
v22（Z-63）：generate 内形参 ledger 遮蔽模块名→改经模块别名调用；replace 补导入。逻辑不变。
测试清单（第25包 contracts）：rules／novice_no_reverse／perfect_claim_reverse／both_sides_penalty／consistency／wolf_framing／counter_frame／accuracy_settles。"""
from __future__ import annotations
import math
from dataclasses import dataclass, replace
import config
TABLE_BUDGET = 400
TOP_K = 3
MIN_WEIGHT = 0.3
RULES: tuple = (
    {"id": "跳神无验", "desc": "跳神职但无报验", "dir": 1.0, "base": 0.6, "depth": 1},
    {"id": "被查杀", "desc": "被报验为查杀", "dir": 1.0, "base": 0.9, "depth": 1},
    {"id": "被金水", "desc": "被报验为金水", "dir": -1.0, "base": 0.6, "depth": 1},
    {"id": "票型矛盾", "desc": "发言归票与实际票不符", "dir": 1.0, "base": 0.5, "depth": 1},
    {"id": "反读·做局", "desc": "反逻辑：太像狼的可能是被做局", "dir": -1.0, "base": 0.4, "depth": 2},
    {"id": "反反·将计就计", "desc": "反读若只利好某人 → 做局者暴露", "dir": 1.0, "base": 0.15, "depth": 3},
)
_RULE = {r["id"]: r for r in RULES}
@dataclass(frozen=True)
class Reading:
    target: int
    action: str
    logic: str  # 正 / 反 / 反反
    depth: int
    dir: float
    weight: float
    evidence: tuple
    reason: str
def depth_pref(persona: dict, profile: dict | None) -> int:
    """读法深度偏好（画像 logic 维：≥80→3／≥60→2／否则 1）。"""
    dims = ((profile or {}).get("dims") or {})
    try:
        lg = float(dims.get("logic", 50))
    except (TypeError, ValueError):
        lg = 50.0
    if lg >= 80:
        return 3
    if lg >= 60:
        return 2
    return 1
def weight_of(rule: dict, pref: int) -> float:
    """规则权重：新手无反读；反反 ≤0.15×depth_pref/3×…（封顶 0.15）。"""
    if rule["depth"] >= 2 and pref < 2:
        return 0.0
    if rule["depth"] >= 3:
        return round(min(rule["base"], 0.15) * (pref / 3.0), 3)
    return float(rule["base"])
def wolf_score(readings: list) -> float:
    """wolf_score=tanh(Σ dir×weight)。输入：Reading 列表；输出：float∈(-1,1)；不抛。"""
    return round(math.tanh(sum(r.dir * r.weight for r in readings)), 3)
def _mk(rule_id: str, target: int, logic: str, pref: int, evidence: tuple, reason: str) -> Reading:
    r = _RULE[rule_id]
    return Reading(target, rule_id, logic, r["depth"], r["dir"], weight_of(r, pref), evidence, reason)
def _my_claims(board: dict, pid: int) -> list:
    return [c for c in board.get("claims") or [] if c["pid"] == pid]
def generate(g, viewer, target: int, board: dict, ledger=None, prefs: dict | None = None) -> list:
    """对目标生成读法（正/反/反反，各 ≤1）。输入：g/viewer/目标/公共板/可选账本/可选画像；输出：list[Reading]；不抛。"""
    if target == viewer.id:
        return []
    pref = depth_pref(g.personas.get(viewer.id) or {}, prefs)
    checks = [c for c in board.get("checks") or [] if c["target"] == target]
    results = {c["result"] for c in checks}
    out: list = []
    ev_check = tuple(f"check:{c['day']}:{c['pid']}:{target}" for c in checks[-2:])
    if "查杀" in results:
        r = _mk("被查杀", target, "正", pref, ev_check, "／".join(f"{c['pid']}号称验你为查杀" for c in checks[-1:]))
        if any(c["role"] in config.GOD_ROLE_NAMES for c in _my_claims(board, target)):
            r = replace(r, weight=min(1.0, r.weight + 0.1), reason=r.reason + "；自称神职却吃查杀（perfect_claim_reverse 上调）")
        out.append(r)
        if pref >= 2:
            out.append(_mk("反读·做局", target, "反", pref, ev_check, "被查杀可能是悍跳者做局"))
        if pref >= 3 and results == {"查杀"}:
            out.append(_mk("反反·将计就计", target, "反反", pref, ev_check, "若反读只利好查杀者 → 查杀者在做局"))
    if "金水" in results:
        out.append(_mk("被金水", target, "正", pref, tuple(f"check:{c['day']}:{c['pid']}:{target}" for c in checks if c["result"] == "金水")[-1:], "被金水"))
    claims = _my_claims(board, target)
    if claims and any(c["role"] in config.GOD_ROLE_NAMES for c in claims) and not any(c["pid"] == target for c in board.get("checks") or []):
        out.append(_mk("跳神无验", target, "正", pref, tuple(f"claim:{c['day']}:{target}:{c['role']}" for c in claims[-2:]), "跳神职但无报验"))
    if ledger is not None:
        from engine import ledger as _ledger_mod  # Z-63：避免形参遮蔽模块名
        for c in _ledger_mod.contradictions(ledger):
            if c["pid"] == target and c["kind"] == "票型":
                out.append(_mk("票型矛盾", target, "正", pref, (f"D{c['day']}:{c['detail']}",), c["detail"]))
                break
    return out
def both_sides_penalty(readings: list) -> float:
    """同一目标正反皆 ≥MIN_WEIGHT → 1（"两边都说"＝0 分），否则 0。"""
    by: dict = {}
    for r in readings:
        by.setdefault(r.target, []).append(r.dir * r.weight)
    for vals in by.values():
        if any(v >= MIN_WEIGHT for v in vals) and any(v <= -MIN_WEIGHT for v in vals):
            return 1.0
    return 0.0
def logic_quality(readings: list) -> float:
    """证据在场占比 ×(1−both_sides_penalty)。输入：Reading 列表；输出：float 0..1；不抛。"""
    if not readings:
        return 0.5
    with_ev = sum(1 for r in readings if r.evidence) / len(readings)
    return round(with_ev * (1.0 - both_sides_penalty(readings)), 3)
def consistency(readings: list) -> bool:
    """同目标 dir×weight 符号一致（反反与正读同号才算一致）。"""
    by: dict = {}
    for r in readings:
        by.setdefault(r.target, set()).add((r.dir * r.weight) > 0)
    return all(len(s) == 1 for s in by.values())
def top_targets(readings: list, k: int = TOP_K) -> list:
    scores: dict = {}
    for r in readings:
        scores[r.target] = scores.get(r.target, 0.0) + r.dir * r.weight
    return [t for t, _ in sorted(scores.items(), key=lambda kv: (-abs(kv[1]), kv[0]))[:k]]
def render_table(readings: list, budget: int = TABLE_BUDGET, top: int = TOP_K) -> str:
    """读法表（Top3；≤400 token）。输入：Reading 列表；输出：str；不抛。"""
    tops = set(top_targets(readings, top))
    rows = [f"{r.target}号[{r.logic}·{r.action}·{r.weight:.2f}]{r.reason}" for r in readings if r.target in tops and r.weight > 0]
    return ("【读法表（Top3 正/反，只作判断依据不作结论）】\n" + "\n".join(rows))[:budget]
def read_action(target: int, readings: list) -> str:
    """"read" 动作：对该目标的正反读法一句话（decisions 第16包）。"""
    rs = [r for r in readings if r.target == target and r.weight > 0]
    if not rs:
        return f"{target}号：暂无正反读法"
    return f"{target}号：" + "；".join(f"{r.logic}读·{r.action}({r.weight:.2f})" for r in rs)
