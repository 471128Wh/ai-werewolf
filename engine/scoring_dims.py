# -*- coding: utf-8 -*-
"""评分簿的软维度（自 engine/scoring.py 拆出）：发言结构 speech_score／声明冲突 claim_conflicts／接地 groundedness_dim／逻辑质量 logic_quality_dim／模板化 template_score／警选参与 election_participation／extra_dims_of，及共享小工具（_clamp/_my_speeches/_BANNED 等）。九维硬指标与 GameArchive 留 scoring.py；全部名字经 engine.scoring 门面转出。"""
from __future__ import annotations
import re
from collections import Counter
import config
from dataclasses import dataclass, field
from engine import glog, emotion


_PUBLIC_TAGS = ("发言", "警上发言", "警长PK", "PK", "遗言", "翻牌发言")


_EVIDENCE_W = re.compile(r"(查杀|金水|报验|验了|票型|发言矛盾|归票|投了)")


_BOTH_SIDES = re.compile(r"(\d+)\s*号(?:是|就是|应该是|肯定是)(狼人|狼|好人|村民)")


def _clamp(x) -> float:
    """clamp [0,100]，保留一位小数（E-01 硬要求）。"""
    return float(max(0.0, min(100.0, round(float(x), 1))))


def _segments(text) -> int:
    """按句末标点计段（D-05 骨架同口径）。"""
    return len([p for p in re.split(r"[。！？]", str(text or "")) if p.strip()])


_BANNED = re.compile(r"\d+(?:\.\d+)?\s*[%％]|±\s*\d|概率|胜率")


def _my_speeches(a, pid) -> list:
    return [s for s in a.speeches if s.get("pid") == pid and s.get("tag") == "发言"]


def _public_speeches(a, pid) -> list:
    return [s for s in a.speeches if s.get("pid") == pid and s.get("tag") in _PUBLIC_TAGS]


def _as_dict(v) -> dict:
    d = dict(v) if hasattr(v, "keys") else v
    return d if isinstance(d, dict) else {}


def _my_claims(a, pid) -> list:
    from engine import evidence as E
    return [c for s in _public_speeches(a, pid) for c in E.extract_claims(pid, str(s.get("text") or ""), int(s.get("day") or 0))]


def claim_conflicts(a, pid) -> int:
    """C22-02 矛盾检测（档案层纯函数）。输入：档案、座位；输出：矛盾次数；不抛。
    身份声明出现多种身份 +1；同一目标查验结果前后不一每次 +1；票型承诺与当日实际放逐票不符每次 +1（无实际票不计）。"""
    es = _my_claims(a, pid)
    n = 0
    roles = {c.value for c in es if c.kind == "身份"}
    if len(roles) > 1:
        n += 1
    seen: dict = {}
    for c in es:
        if c.kind != "查验":
            continue
        prev = seen.get(c.target)
        if prev is not None and prev != c.value:
            n += 1
        seen[c.target] = c.value
    actual = {}
    for v in a.votes:
        d = _as_dict(v)
        if d.get("kind") in ("放逐", "放逐PK") and pid in (d.get("ballots") or {}):
            actual[d.get("day")] = int(d["ballots"][pid])
    for c in es:
        if c.kind == "票型" and c.day in actual and c.target is not None and actual[c.day] != c.target:
            n += 1
    return n


def speech_score(a, pid) -> float:
    """发言维度：长度适配 40%＋三段式 40%＋禁数值 20%；无发言→50。
    v22（C22-02）：每次声明矛盾再扣 10（无矛盾＝基线公式同值）。"""
    ss = _my_speeches(a, pid)
    if not ss:
        return 50.0
    texts = [str(s.get("text") or "") for s in ss]
    avg = sum(len(t) for t in texts) / len(texts)
    len_sc = 100.0 if 120 <= avg <= 600 else max(0.0, 100.0 - abs(avg - (120 if avg < 120 else 600)) / 4)
    seg_ok = 100.0 * sum(_segments(t) == 3 for t in texts) / len(texts)
    banned = 100.0 * sum(bool(_BANNED.search(t)) for t in texts) / len(texts)
    return _clamp(0.4 * len_sc + 0.4 * seg_ok + 0.2 * (100.0 - banned) - 10.0 * claim_conflicts(a, pid))


def groundedness_dim(a, pid) -> float:
    """C22-03 可回溯维：引用他人票型/报验（"X号投了Y号""X号报验Y号"）在档案记录里的命中比例；无引用→50（缺数据）。"""
    from engine import evidence as E
    votes = {(vid, int(t)) for v in a.votes if _as_dict(v).get("kind") in ("放逐", "放逐PK") for vid, t in (_as_dict(v).get("ballots") or {}).items()}
    checks = {(c.pid, c.target) for s in a.speeches if s.get("tag") in _PUBLIC_TAGS for c in E.extract_claims(int(s["pid"]), str(s.get("text") or ""), int(s.get("day") or 0)) if c.kind == "查验"}
    total = hit = 0
    for s in _public_speeches(a, pid):
        t = str(s.get("text") or "")
        for m in E._CITED_VOTE.finditer(t):
            total += 1
            hit += (int(m.group(1)), int(m.group(2))) in votes
        for m in E._CITED_CHECK.finditer(t):
            total += 1
            hit += (int(m.group(1)), int(m.group(2))) in checks
    return 50.0 if total == 0 else _clamp(100.0 * hit / total)


def logic_quality_dim(a, pid) -> float:
    """C22-05 逻辑质量（档案层代理）：证据引用占比×(1−"两边都说"占比)；无发言→50。读法表本体在 engine/logic。"""
    ss = _my_speeches(a, pid)
    if not ss:
        return 50.0
    texts = [str(s.get("text") or "") for s in ss]
    ev = sum(1 for t in texts if _EVIDENCE_W.search(t)) / len(texts)
    both = 0
    for t in texts:
        by: dict = {}
        for m in _BOTH_SIDES.finditer(t):
            by.setdefault(m.group(1), set()).add("狼" if m.group(2) in ("狼人", "狼") else "好")
        both += any(len(v) > 1 for v in by.values())
    return _clamp(100.0 * ev * (1.0 - both / len(texts)))


def template_score(a, pid) -> float:
    """Z-20/Z-47 模板化指标：同座位公开发言雷同度，count−1 口径（首次出现不计重复）。
    无发言→50；repeats＝Σ(count−1)；分＝100×(1−repeats/条数)；"两同一异"（3 条 2 同）＝1 次重复→66.7。"""
    ss = [s for s in _public_speeches(a, pid) if str(s.get("text") or "").strip()]
    if not ss:
        return 50.0
    cnt = Counter(str(s.get("text") or "") for s in ss)
    repeats = sum(c - 1 for c in cnt.values())
    return _clamp(100.0 * (1.0 - repeats / len(ss)))


def election_participation(a, pid) -> dict:
    """Z-54（F-01 警选参与度）：{"ran": 是否上警, "votes": 警长/警长PK 投票次数}。输入：档案、座位；输出：dict；不抛。"""
    ran = any(_as_dict(v).get("kind") == "上警" and pid in (_as_dict(v).get("runners") or []) for v in a.votes)
    n = sum(1 for v in a.votes if _as_dict(v).get("kind") in ("警长", "警长PK") and pid in (_as_dict(v).get("ballots") or {}))
    return {"ran": ran, "votes": n}


def extra_dims_of(a) -> dict:
    """E-01 扩展维（不计入九维）：{pid: {template, logic_quality, groundedness, election}}。旧存档缺字段→复盘时重算。"""
    return {p["pid"]: {"template": template_score(a, p["pid"]), "logic_quality": logic_quality_dim(a, p["pid"]), "groundedness": groundedness_dim(a, p["pid"]), "election": election_participation(a, p["pid"])} for p in a.players}
