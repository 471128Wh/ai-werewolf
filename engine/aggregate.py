# -*- coding: utf-8 -*-
"""无源件补写（v3.15 M-08）｜契约来源：消费方 review.py＋测试（test_review 14 例／test_scoring）。
评审聚合：九维 DIMS；选票校验；Borda 计分；LVP 需≥2票；维度中位数（非均值）；combined 权重 0.6/0.4。"""
from __future__ import annotations
from collections import Counter
from statistics import median

DIMS = ("info", "logic", "speech", "mind", "tactic", "team", "rules", "lead", "adapt")
POINTS = {"mvp": 3, "svp": 2, "lvp": -2}


def validate_ballot(b, voter, others):
    """选票校验。输入：选票、投票者、可选名单（不含投票者）；输出：None 或错误原因；不抛。"""
    if not isinstance(b, dict):
        return "选票非 dict"
    picks = [b.get(k) for k in POINTS if b.get(k) is not None]
    if len(set(picks)) < len(picks):
        return "MVP/SVP/LVP 重复"
    for x in picks:
        if x not in others and x != voter:
            return "票选对象不在名单"
    dims = b.get("dims") or {}
    for pid in others:
        d = dims.get(pid)
        if not isinstance(d, dict) or any(k not in d for k in DIMS):
            return "维度分缺失"
    return None


def median_dims(ballots) -> dict:
    """各座位维度中位数（非均值——极端票不可拉动）。"""
    acc: dict = {}
    for b in ballots:
        for pid, d in (b.get("dims") or {}).items():
            for k in DIMS:
                v = d.get(k) if isinstance(d, dict) else None
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    acc.setdefault(pid, {}).setdefault(k, []).append(float(v))
    return {pid: {k: median(vs) for k, vs in d.items()} for pid, d in acc.items()}


def finalize(ballots, hard_total, weights=(0.6, 0.4)) -> dict:
    """聚合。输入：选票列表、九维均分 {pid: float}、(Borda 权重, 硬指标权重)；输出：dict（mvp/svp/lvp/lvp_note/counts/borda/peer_dims/combined）；不抛。"""
    counts = {k: dict(Counter(b[k] for b in ballots if b.get(k) is not None)) for k in POINTS}
    borda: dict = {}
    for b in ballots:
        for k, pts in POINTS.items():
            if b.get(k) is not None:
                borda[b[k]] = borda.get(b[k], 0) + pts
    pids = sorted(set(borda) | set(hard_total))

    def _top(k):
        c = counts[k]
        return max(pids, key=lambda x: (c.get(x, 0), borda.get(x, 0), -x)) if c else None

    lvp_counts = counts["lvp"]
    lvp, lvp_note = None, None
    if lvp_counts:
        cand = max(lvp_counts, key=lambda x: (lvp_counts[x], -x))
        if lvp_counts[cand] >= 2:
            lvp = cand
        else:
            lvp_note = f"LVP 需≥2票才生效（{cand}号仅 {lvp_counts[cand]} 张 LVP 票）"
    w_b, w_h = tuple(weights) if isinstance(weights, (tuple, list)) and len(weights) == 2 else (0.6, 0.4)
    hb = max(hard_total.values()) if hard_total else 0
    bb = max(borda.values()) if borda else 0
    combined = {x: round(w_b * (borda.get(x, 0) / bb if bb else 0) + w_h * (hard_total.get(x, 0) / hb if hb else 0), 3) for x in pids}
    return {"mvp": _top("mvp"), "svp": _top("svp"), "lvp": lvp, "lvp_note": lvp_note, "counts": counts, "borda": borda, "peer_dims": median_dims(ballots), "combined": combined}
