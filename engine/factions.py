# -*- coding: utf-8 -*-
"""C22-07 派系识别（v22.0-snap-007，P1）：票向量聚类成"派系"并进怀疑度。
契约（纯函数、零 LLM、不抛）：
- vote_vectors(g) -> dict[int, list[int|None]]：每座位按放逐/放逐PK 轮次的投票向量。
- clusters(g, min_agree=0.6) -> list[dict{members, agreement}]：贪心聚类（一致率≥min_agree 同派）；票数不足→[]（无派系）。
- faction_bias(g, viewer, cls) -> dict[int, float]：派系均值怀疑（viewer 的 g.beliefs/7）≥0.5 → 其余成员加疑 0.5×均值（进 C22-04）。
- render(cls, bias=None, budget=200) -> str：派系行（prompts 第16包接线）。"""
from __future__ import annotations

MIN_ROUNDS = 2


def vote_vectors(g) -> dict:
    """每座位投票向量（放逐类轮次；弃票=None）。"""
    rounds = [dict(v) if hasattr(v, "keys") else v for v in g.votes]
    rounds = [v for v in rounds if v.get("kind") in ("放逐", "放逐PK")]
    out: dict = {}
    for pid in range(1, 13):
        out[pid] = [(v.get("ballots") or {}).get(pid) for v in rounds]
    return out


def _agree(a: list, b: list) -> float:
    both = [(x, y) for x, y in zip(a, b) if x is not None and y is not None]
    return sum(1 for x, y in both if x == y) / len(both) if both else 0.0


def clusters(g, min_agree: float = 0.6) -> list:
    """贪心聚类。输入：g、阈值；输出：list[{members, agreement}]；不抛。"""
    vec = vote_vectors(g)
    voters = [p for p, v in vec.items() if any(x is not None for x in v) and p in {q.id for q in g.players if q.alive}]
    if len(voters) < MIN_ROUNDS or (vec[voters[0]] if voters else []).count(None) >= len(vec[voters[0]]) - 1:
        return []
    cls: list = []
    for p in voters:
        placed = False
        for c in cls:
            if _agree(vec[p], vec[c["members"][0]]) >= min_agree:
                c["members"].append(p)
                placed = True
                break
        if not placed:
            cls.append({"members": [p], "agreement": 1.0})
    for c in cls:
        if len(c["members"]) > 1:
            c["agreement"] = round(sum(_agree(vec[m], vec[c["members"][0]]) for m in c["members"][1:]) / (len(c["members"]) - 1), 2)
    return [c for c in cls if len(c["members"]) >= 2]


def faction_bias(g, viewer, cls: list) -> dict:
    """派系均值怀疑≥0.5 → 其余成员加疑 0.5×均值（viewer 不加自己）。"""
    out: dict = {}
    mine = g.beliefs.get(viewer.id, {}) or {}
    for c in cls:
        members = [m for m in c["members"] if m != viewer.id]
        if len(members) < 2:
            continue
        avg = sum(float(mine.get(m, 0)) for m in members) / len(members) / 7.0
        if avg >= 0.5:
            for m in members:
                out[m] = round(0.5 * avg, 2)
    return out


def render(cls: list, bias: dict | None = None, budget: int = 200) -> str:
    """派系行渲染。"""
    if not cls:
        return ""
    parts = [f"{{{'、'.join(str(m) for m in c['members'])}}}号票型一致({c['agreement']})" + ("".join(f"；{m}号+{bias[m]}" for m in c["members"] if bias and m in bias)) for c in cls]
    return "【派系（票型聚类，只作先验）】" + "；".join(parts)[:budget]
