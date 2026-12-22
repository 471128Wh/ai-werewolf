# -*- coding: utf-8 -*-
"""无源件补写（v3.15 M-06）｜契约来源：消费方 decisions／prompts／eval／postgame／web＋测试（test_recall 6 例）。
信念与言行核对：怀疑度更新（封顶 BIAS_CEIL）／渲染口吻（先验非结论）／言行核对（只比每日首轮放逐）／声明表／终局吸收。"""
from __future__ import annotations
import re
from engine.types import by_id

BIAS_CEIL = 7
_POS_TAIL = "旧怨/怀疑只是先验：先听他发言，要指认必须拿本局证据"
_SAID = re.compile(r"我投\s*(\d+)\s*号")
_ID = re.compile(r"我(?:是|跳|悍跳)\s*(预言家|女巫|守卫|猎人|白痴|骑士|通灵师|守墓人|摄梦人|狼人)")
_CHECK = re.compile(r"(?:验了|验过|查了|查验|查杀|金水)\s*(\d+)\s*号")


def update_beliefs(g, viewer, deltas) -> int:
    """信念更新：非法座位／自己／死者计 0；累加后 clamp [-BIAS_CEIL, BIAS_CEIL]；返回入库条数。输入：g/视角/增量列表；输出：int；不抛。"""
    n = 0
    cur = g.beliefs.setdefault(viewer.id, {})
    for d in deltas or []:
        if not isinstance(d, dict):
            continue
        try:
            t = int(d.get("target"))
        except (TypeError, ValueError):
            continue
        delta = d.get("delta")
        if isinstance(delta, bool) or not isinstance(delta, (int, float)):
            continue
        if not (1 <= t <= 12) or t == viewer.id or not by_id(g, t).alive:
            continue
        cur[t] = max(-BIAS_CEIL, min(BIAS_CEIL, int(cur.get(t, 0)) + int(delta)))
        n += 1
    return n


def render_beliefs(g, viewer) -> str:
    """怀疑度渲染（口吻：先验非结论）。无存活目标信念→空串。"""
    live = {t: s for t, s in g.beliefs.get(viewer.id, {}).items() if s and 1 <= t <= 12 and by_id(g, t).alive}
    if not live:
        return ""
    rs = g.belief_reasons.get(viewer.id, {})
    parts = [f"{t}号{s}/10" + (f"（{rs[t]}）" if rs.get(t) else "") for t, s in sorted(live.items())]
    return "【你的怀疑度（0–10，仅先验）】" + "；".join(parts) + f"。{_POS_TAIL}。"


def fact_check(g) -> list:
    """言行核对：每日首轮放逐票 vs 当日发言'我投X号'（PK 不比）。输出：矛盾串列表；不抛。"""
    out: list = []
    seen_days: set = set()
    for v in g.votes:
        if v.get("kind") != "放逐" or v.get("day") in seen_days:
            continue
        seen_days.add(v.get("day"))
        bl = v.get("ballots") or {}
        for s in g["speeches"]:
            if s.get("day") != v.get("day") or s.get("pid") not in bl:
                continue
            m = _SAID.search(str(s.get("text") or ""))
            if not m:
                continue
            said, actual = int(m.group(1)), bl[s["pid"]]
            if said != actual:
                out.append(f"{s['pid']}号第{v.get('day')}天说投{said}号，实际投{actual}号")
    return out


def claims_table(g) -> list:
    """声明表：每座位自称身份／报验目标。输出：行列表；不抛。"""
    out: list = []
    for s in g["speeches"]:
        t = str(s.get("text") or "")
        m = _ID.search(t)
        checks = [int(x.group(1)) for x in _CHECK.finditer(t)]
        if not m and not checks:
            continue
        part = f"{s.get('pid')}号"
        if m:
            part += f"自称{m.group(1)}"
        if checks:
            part += " 报验" + "、".join(f"{c}号" for c in checks)
        out.append(part)
    return out


def absorb(g) -> dict:
    """终局吸收：声明数与言行矛盾数写入 eval_meta（claims／contradictions）。输入：g；输出：eval_meta；不抛。"""
    em = g.setdefault("eval_meta", {})
    em["claims"] = len(claims_table(g))
    em["contradictions"] = len(fact_check(g))
    return em
