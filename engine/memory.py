# -*- coding: utf-8 -*-
"""无源件补写（v3.15 M-05）｜契约来源：消费方 day._polish_speech／prompts.private_info／badgeflow.targets＋测试（test_memory 12 例）。
发言记忆：预告检测与剥除；事实核查（只比对放逐类票；ballots None 不崩）；五类私有记忆渲染；发言摘要表；声明索引。"""
from __future__ import annotations
import re

_META_PATS = (r"^我先回应", r"^我先说", r"^待会儿我", r"^下面我来说", r"^我先总结", r"^我先概括", r"^我的发言逻辑", r"^作为\s*AI", r"^作为一个\s*AI")
_CLAUSE = "，,。！？；;、"
_ID = re.compile(r"我(?:是|跳|悍跳)\s*(预言家|女巫|守卫|猎人|白痴|骑士|通灵师|守墓人|摄梦人|狼人)")
_CHECK = re.compile(r"(?:验了|验过|查了|查验|查杀|金水)\s*(\d+)\s*号")
_REPORTED = re.compile(r"(\d+)\s*号(?:报验了|报验说|报验|验了|验过|查验了|查验|查了)\s*(\d+)\s*号")
_SAID_VOTE = re.compile(r"(\d+)\s*号投(?:了)?\s*(\d+)\s*号")


def _head(text) -> str:
    t = str(text or "")
    cut = min([i for i, ch in enumerate(t) if ch in _CLAUSE] or [len(t)])
    return t[:cut]


def meta_preamble(text) -> bool:
    """预告／元描述开头检测：首小句命中 _META_PATS 即真。输入：文本；输出：bool；不抛。"""
    head = _head(text)
    return any(re.search(p, head) for p in _META_PATS)


def strip_meta(text) -> str:
    """剥除预告首句：首小句命中则返回其后正文；否则原样 strip。"""
    t = str(text or "")
    head = _head(t)
    if meta_preamble(head) and len(t) > len(head):
        return t[len(head):].lstrip(_CLAUSE).strip()
    return t.strip()


def _claim_index(g) -> dict:
    """声明索引 {pid: {"role": 自称身份, "checks": [报验目标]}}——只含有声明的座位。"""
    idx: dict = {}
    for s in g["speeches"]:
        pid = s.get("pid")
        c = idx.setdefault(pid, {"role": None, "checks": []})
        t = str(s.get("text") or "")
        m = _ID.search(t)
        if m:
            c["role"] = m.group(1)
        for mm in _CHECK.finditer(t):
            tgt = int(mm.group(1))
            if tgt not in c["checks"]:
                c["checks"].append(tgt)
    out: dict = {}
    for pid, c in idx.items():
        if not c.get("role") and not c.get("checks"):
            continue
        out[pid] = c
    return out


def validate_speech_facts(g, p, text) -> list:
    """事实核查：引用他人报验须有本人报验记录；引用票型（X号投了Y号）须与放逐类记录一致。输入：g/发言者/文本；输出：错误串列表；不抛。"""
    errs: list = []
    idx = _claim_index(g)
    t = str(text or "")
    for m in _REPORTED.finditer(t):
        who, tgt = int(m.group(1)), int(m.group(2))
        c = idx.get(who)
        if not c:
            errs.append(f"{who}号没有报过验（无人报验{tgt}号）——引用编造")
        elif tgt not in (c.get("checks") or []):
            errs.append(f"{who}号没有报验过{tgt}号——引用编造")
    votes = [dict(v) if hasattr(v, "keys") else v for v in g.votes if v.get("kind") in ("放逐", "放逐PK")]
    for m in _SAID_VOTE.finditer(t):
        who, said = int(m.group(1)), int(m.group(2))
        actuals = [(v.get("ballots") or {}).get(who) for v in votes]
        if not actuals or all(a is None for a in actuals):
            errs.append(f"{who}号投{said}号：票型记录里没有这票")
        elif all(a != said for a in actuals):
            errs.append(f"{who}号投{said}号：实际投的是{actuals[-1]}号")
    return errs


def notebook_text(g, p) -> str:
    """五类私有记忆：信念（N号分/10＋理由）／判读／笔记／近期攻击／私密夜间记录（验／守墓——无目标不出'守墓号'病句）。"""
    lines: list = []
    rs = g.belief_reasons.get(p.id, {})
    for t, s in sorted(g.beliefs.get(p.id, {}).items(), key=lambda kv: -kv[1]):
        lines.append(f"怀疑：{t}号{s}/10" + (f"（{rs[t]}）" if rs.get(t) else ""))
    reads = g["opponent_reads"].get(p.id, [])
    if reads:
        lines.append("判读：" + "；".join(f"{r['target']}号{r['verdict']}" for r in reads[-5:]))
    notes = g["memory_notes"].get(p.id, [])
    if notes:
        lines.append("笔记：" + "；".join(str(x) for x in notes[-4:]))
    atk = g["recent_attacks"].get(p.id, [])
    if atk:
        lines.append("近期公开攻击过我的座位：" + "、".join(str(a) for a in atk[-4:]))
    for e in g["night_log"]:
        if e.get("actor") != p.id:
            continue
        if e.get("kind") == "验":
            lines.append(f"第{e['night']}夜验{e['target']}号={e.get('result', '未知')}")
        elif e.get("kind") == "守墓":
            tgt = e.get("target")
            if tgt is None:
                lines.append(f"第{e['night']}夜守墓：{e.get('result', '无信息')}")
            else:
                lines.append(f"第{e['night']}夜守墓：{tgt}号={e.get('result', '未知')}")
    return "\n".join(lines) if lines else "（暂无私有记忆）"


def speech_summary_table(g) -> str:
    """发言摘要表（引用唯一依据）：每座位身份声明／报验＋放逐票型。输入：g；输出：表串；不抛。"""
    idx = _claim_index(g)
    rows: list = []
    for pid, c in sorted(idx.items(), key=lambda kv: (kv[0] is None, kv[0])):
        part = f"{pid}号"
        if c.get("role"):
            part += f" 自称{c['role']}"
        if c.get("checks"):
            part += " 报验" + "、".join(f"{t}号" for t in c["checks"])
        rows.append(part)
    for v in g.votes:
        if v.get("kind") not in ("放逐", "放逐PK"):
            continue
        bl = v.get("ballots") or {}
        rows.append(f"第{v.get('day')}天{v['kind']}：" + "、".join(f"{a}→{b}" for a, b in bl.items()))
    return "\n".join(rows)
