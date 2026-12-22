# -*- coding: utf-8 -*-
"""T2-7 发言质量管线（v22.0-snap-007，P1）：自相似度＋人味评分＋N=3 择优；X22-04 反应型接话检查；开关默认关。
契约（零 LLM、不抛）：
- self_similarity(texts) -> 0..1：候选间字符二元组 Jaccard 最大值（同质化检测；>0.8 视为雷同）。
- human_likeness(text) -> 0..1：人味启发式——短句占比／对话接话词／无禁数值元描述／长度 120–600／有座位指代／三段式。
- pick_best(candidates) -> (text, score, self_sim)：N=3 择优（经 judge.best_of；PIPELINE_ON 默认 False＝旧单候选路径）。
- quotes_prev(text, prev) -> bool：是否引用上一位（≥4 字连续片段或点名其座位号）；reactive_ok(text, prev, persona) -> bool：
  反应型人设（aggression ≥ REACTIVE_MIN）须引用前一位（X22-04；REACTIVE_MIN 与 night.REACTIVE_MIN 同值）。"""
from __future__ import annotations
import re

PIPELINE_ON = False
N_BEST = 3
REACTIVE_MIN = 0.6  # 与 night.REACTIVE_MIN 同值（单源声明）
_BANNED = re.compile(r"\d+(?:\.\d+)?\s*[%％]|概率|胜率|作为AI|作为一个AI|元描述")
_HOOK = re.compile(r"(你刚|你说的|你上一句|我刚听|说一下|回应|反驳|同意你|不同意你)")
_SHORT = re.compile(r"[，,。！？；]")


def _bigrams(t: str) -> set:
    s = re.sub(r"\s+", "", str(t or ""))
    return {s[i:i + 2] for i in range(len(s) - 1)}


def self_similarity(texts: list) -> float:
    """候选间最大 Jaccard（<2 候选→0）。"""
    ts = [t for t in (texts or []) if str(t or "").strip()]
    if len(ts) < 2:
        return 0.0
    bs = [_bigrams(t) for t in ts]
    return max((round(len(a & b) / len(a | b), 3) for i, a in enumerate(bs) for b in bs[i + 1:] if (a or b)), default=0.0)


def human_likeness(text: str) -> float:
    """人味评分 0..1：短句占比 30%＋接话词 20%＋无禁表达 20%＋长度适中 15%＋座位指代 15%。"""
    t = str(text or "")
    if not t.strip():
        return 0.0
    segs = [s for s in _SHORT.split(t) if s.strip()]
    short = sum(1 for s in segs if len(s) <= 18) / len(segs) if segs else 0.0
    hook = 1.0 if _HOOK.search(t) else 0.0
    clean = 0.0 if _BANNED.search(t) else 1.0
    length = 1.0 if 120 <= len(t) <= 600 else (0.5 if 60 <= len(t) < 120 or 600 < len(t) <= 700 else 0.0)
    seat = 1.0 if re.search(r"\d+\s*号", t) else 0.0
    return round(0.3 * short + 0.2 * hook + 0.2 * clean + 0.15 * length + 0.15 * seat, 3)


def pick_best(candidates: list) -> tuple:
    """N=3 择优：PIPELINE_ON 关 → 第一候选（旧路径）；开 → 经 judge.best_of（人味评分、同分取差异大者）。"""
    cands = [str(c or "") for c in (candidates or []) if str(c or "").strip()]
    if not cands:
        return "", 0.0, 0.0
    if not PIPELINE_ON or len(cands) == 1:
        return cands[0], human_likeness(cands[0]), self_similarity(cands)
    from engine import judge
    return judge.best_of(cands, human_likeness)


def quotes_prev(text: str, prev) -> bool:
    """是否引用上一位：含 prev 的 ≥4 字连续片段，或点名其座位号（prev 为 (pid, text) 或 str）。"""
    pid, ptxt = (prev if isinstance(prev, tuple) and len(prev) == 2 else (None, prev))
    t = str(text or "")
    p = re.sub(r"\s+", "", str(ptxt or ""))
    if len(p) >= 4:
        compact = re.sub(r"\s+", "", t)
        if any(p[i:i + 4] in compact for i in range(0, len(p) - 3, 2)):
            return True
    return bool(pid is not None and re.search(rf"{pid}\s*号", t))


def reactive_ok(text: str, prev, persona: dict | None = None) -> bool:
    """反应型人设（aggression ≥ REACTIVE_MIN）须引用前一位；非反应型恒 True。"""
    try:
        a = float((persona or {}).get("aggression", 0.5))
    except (TypeError, ValueError):
        a = 0.5
    return True if a < REACTIVE_MIN else quotes_prev(text, prev)
