# -*- coding: utf-8 -*-
"""W22-04 回放渲染器 v1（v22.0-snap-007，P1）：快照纯函数＋按天渲染＋增量。
契约（零 LLM、只读、不抛）：
- snapshot(g) -> dict：board_id/winner/day/phase、deaths（dict 化）、votes（dict 化）、speeches、decisions（glog.query 全量）、timeline（timeline.build）。
- days(snap) -> list[int]：出现过的天数（去重升序；0 天含开局）。
- render(snap, day=None) -> str：按天渲染（死讯→发言→票→决策快照）；day None → 最后一天。
- step(snap, cursor) -> list：决策快照增量（cursor＝已看条数）。
消费：web /api/replay、/replay。"""
from __future__ import annotations
from engine import glog, timeline


def snapshot(g) -> dict:
    return {"board_id": g.board_id, "winner": g.winner, "day": g["day"], "phase": g["phase"],
            "deaths": [dict(d) if hasattr(d, "keys") else d for d in g.deaths],
            "votes": [dict(v) if hasattr(v, "keys") else v for v in g.votes],
            "speeches": [dict(s) for s in g["speeches"]],
            "decisions": glog.query(g), "timeline": timeline.build(g)}


def days(snap: dict) -> list:
    ds = {0} | {int(d.get("day") or 0) for d in (snap or {}).get("deaths", [])} \
        | {int(s.get("day") or 0) for s in (snap or {}).get("speeches", [])} | {int(v.get("day") or 0) for v in (snap or {}).get("votes", [])} \
        | {int(s.get("day") or 0) for s in (snap or {}).get("decisions", [])}
    return sorted(ds)


def render(snap: dict, day: int | None = None) -> str:
    s = snap or {}
    d = int(day if day is not None else s.get("day") or 0)
    lines = [f"== 第{d}天（板 {s.get('board_id')}，胜方 {s.get('winner') or '未定'}）=="]
    for x in s.get("deaths", []):
        if int(x.get("day") or 0) == d:
            lines.append(f"倒牌：{x.get('pid')}号（{x.get('cause')}）")
    for x in s.get("speeches", []):
        if int(x.get("day") or 0) == d:
            lines.append(f"{x.get('pid')}号[{x.get('tag') or '发言'}] {str(x.get('text') or '')[:120]}")
    for x in s.get("votes", []):
        if int(x.get("day") or 0) == d:
            lines.append(f"票型 {x.get('kind')}：{x.get('tally') or '—'}" + (f"（归票{x.get('call')}号）" if x.get("call") else ""))
    for x in s.get("decisions", []):
        if int(x.get("day") or 0) == d:
            lines.append(f"决策 #{x.get('t')} {x.get('kind')} {x.get('actor')}号 → {x.get('parsed')}")
    return "\n".join(lines)


def step(snap: dict, cursor: int) -> list:
    """决策快照增量：cursor＝已看条数（重连带 cursor）。"""
    return list((snap or {}).get("decisions", []))[max(0, int(cursor)):][:50]
