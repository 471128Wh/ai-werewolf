# -*- coding: utf-8 -*-
"""W22-02 时间线视图（v22.0-snap-007，P1）：聚合纯函数。
契约（零 LLM、只读、不抛）：
- build(g) -> list[dict{day, phase, kind, text, pid?, order}]：死讯（暗牌不亮身份）／竞选状态与上警名单／公开发言（全文）／票型与归票／警徽流向／自爆计数，按 (day, order) 排序。
- render(events, budget=4000) -> str：行渲染（超预算取最新）。
- compare_decisions(base, alt) -> list[dict{day, kind, actor, base, alt}]：W22-06 决策对比——按 (day, kind, actor) 配对，parsed 不同即列。
消费：web /api/timeline、/api/compare、/api/replay（replay.snapshot 带时间线）。"""
from __future__ import annotations
ORDER = {"death": 0, "election": 1, "speech": 2, "vote": 3, "badge": 4, "detonations": 5}
RENDER_BUDGET = 4000


def _as_dict(v) -> dict:
    d = dict(v) if hasattr(v, "keys") else v
    return d if isinstance(d, dict) else {}


def build(g) -> list:
    """时间线聚合。输入：g；输出：事件列表（按天、日内序）；不抛。"""
    out: list = []
    for d in g.deaths:
        out.append({"day": d.get("day"), "phase": "夜", "kind": "death", "pid": d.get("pid"), "order": 0, "text": f"{d.get('pid')}号倒牌（{d.get('cause')}）——暗牌不亮身份"})
    out.append({"day": g["day"], "phase": g["phase"], "kind": "election", "order": 1, "text": f"竞选状态 {g.get('election_state')}；上警 {g.get('election_runners') or '—'}"})
    for s in g["speeches"]:
        out.append({"day": s.get("day"), "phase": "白天", "kind": "speech", "pid": s.get("pid"), "order": 2, "text": f"{s.get('pid')}号[{s.get('tag') or '发言'}] {str(s.get('text') or '')}"})
    for v in g.votes:
        d = _as_dict(v)
        out.append({"day": d.get("day"), "phase": "白天", "kind": "vote", "order": 3, "text": f"{d.get('kind')}：{d.get('tally') or '—'}" + (f"（警长归票{d.get('call')}号）" if d.get("call") else "") + ("（上警名单 " + "、".join(str(x) for x in (d.get("runners") or [])) + "）" if d.get("runners") else "")})
    for e in g.get("sheriff_flow") or []:
        out.append({"day": g["day"], "phase": "白天", "kind": "badge", "order": 4, "text": f"警徽流向 {e.get('from')}→{e.get('to')}"})
    if int(g.get("detonations_total") or 0):
        out.append({"day": g["day"], "phase": "白天", "kind": "detonations", "order": 5, "text": f"自爆 {g.get('detonations_total')} 次"})
    return sorted(out, key=lambda e: (int(e.get("day") or 0), e["order"]))


def render(events: list, budget: int = RENDER_BUDGET) -> str:
    """行渲染：D{day} {phase} [kind] text；超预算保留最新行。"""
    lines = [f"D{e.get('day') or 0} {e.get('phase', '')} [{e['kind']}] {e['text']}" for e in (events or [])]
    while lines and sum(len(x) for x in lines) > budget:
        lines.pop(0)
    return "\n".join(lines)


def compare_decisions(base: list, alt: list) -> list:
    """W22-06 决策对比：按 (day, kind, actor) 配对；parsed 不同即列（base/alt 原文并列，不判优劣）。"""
    idx = {(s.get("day"), s.get("kind"), s.get("actor")): s for s in (base or [])}
    out = []
    for s in (alt or []):
        key = (s.get("day"), s.get("kind"), s.get("actor"))
        b = idx.get(key)
        if b is None or b.get("parsed") != s.get("parsed"):
            out.append({"day": key[0], "kind": key[1], "actor": key[2], "base": (b or {}).get("parsed"), "alt": s.get("parsed"), "alt_raw": str(s.get("raw") or "")[:80]})
    return out
