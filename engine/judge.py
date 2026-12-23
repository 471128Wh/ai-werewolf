# -*- coding: utf-8 -*-
"""N22-02 LLM-as-judge（v22.0-snap-007，P1）：成对/单项评审的 prompt＋schema＋解析＋预算；默认关。
契约（零 LLM 调用——调用方经 llm.ask_messages 取文本后交本模块解析）：
- JUDGE_ENABLED 默认 False（开关）；JUDGE_BUDGET 每局最多 3 次 judge 调用（预算上限，调用方经 budget_used() 计数）。
- build_prompt(target_text, rubric=RUBRIC, swap=False) -> str：rubric 锚定五条；swap=True 时把两位被评者位置互换（去偏）。
- parse_verdict(txt) -> dict|None：{"score": 1..5, "reason": ≤60 字, "stars": 1..5}；越界/非 JSON → None（失败→跳过）。
- self_similarity(a, b) -> float：字符二元组 Jaccard；评审文本与被评文本 ≥ SELF_SIM_ABSTAIN → 弃权（独立性）。
- pick_judges(candidates, target_slug, k=3) -> [slug]：评审与被评不同族（FAMILY_OF 映射；缺→以 slug 自身为族）。
- swap_pair(a, b) -> [(a, b), (b, a)]：位置交换两种顺序，分数取均值。
- best_of(candidates, score_fn) -> (text, score, self_sim)：N=3 择优（score_fn 零 LLM，如 speech_pipeline.human_likeness）。
- aggregate_ratings(ratings) -> {"mean", "median", "count", "stars"}：1–5 星众包（/api/rate 第21包消费）。
消费：review（同行票的补充）、W22-06 决策对比、web /api/rate；失败→跳过（不影响复盘旧路径）。"""
from __future__ import annotations
import json
import re
import statistics

JUDGE_ENABLED = False
JUDGE_BUDGET = 3
PROMPT_VERSION = "judge-v22.0-snap-007"
SCORE_MIN, SCORE_MAX = 1, 5
SELF_SIM_ABSTAIN = 0.8
RUBRIC: tuple = ("依据本局证据（查杀/金水/票型/发言矛盾）", "逻辑自洽（狼可以撒谎但不能自相矛盾）", "接话与回应（点名前一位并针对内容）", "无禁数值/元描述/场外", "给出具体归票或判断")
FAMILY_OF: dict = {}  # slug→厂商/模型族（项目方填真实映射；缺→以 slug 自身为族）
_used = {"calls": 0}


def budget_reset() -> None:
    _used["calls"] = 0


def budget_used() -> int:
    return int(_used["calls"])


def budget_take() -> bool:
    """取一次预算；超 JUDGE_BUDGET → False（调用方跳过评审）。"""
    if _used["calls"] >= JUDGE_BUDGET:
        return False
    _used["calls"] += 1
    return True


def family_of(slug: str) -> str:
    return str(FAMILY_OF.get(slug) or (str(slug).split("-", 1)[-1] if "-" in str(slug) else slug))  # N22-02：未登记 slug 按 '-' 后缀归族


def pick_judges(candidates: dict, target_slug: str, k: int = 3) -> list:
    """评审与被评不同族：candidates {slug: ...}；排除同族后取前 k。"""
    fam = family_of(target_slug)
    return [s for s in candidates if family_of(s) != fam][:k]


def _bigrams(t: str) -> set:
    s = re.sub(r"\s+", "", str(t or ""))
    return {s[i:i + 2] for i in range(len(s) - 1)}


def self_similarity(a: str, b: str) -> float:
    """字符二元组 Jaccard（0..1）。"""
    x, y = _bigrams(a), _bigrams(b)
    return round(len(x & y) / len(x | y), 3) if (x or y) else 0.0


def build_prompt(target_text: str, rubric: tuple = RUBRIC, swap: bool = False) -> str:
    """评审 prompt：rubric 锚定；swap=True 声明位置已交换（去偏）；只回 JSON。"""
    lines = "\n".join(f"{i + 1}. {r}" for i, r in enumerate(rubric))
    return (f"你是狼人杀发言评审（{PROMPT_VERSION}）。按以下 rubric 给这段发言打 1–5 分并给 ≤60 字理由：\n{lines}\n"
            + ("（注意：本次两位被评者位置已交换，请独立评分，不受上一轮顺序影响）\n" if swap else "")
            + "只输出 JSON：{\"score\": 1到5整数, \"reason\": \"≤60字\", \"stars\": 1到5整数}\n【被评发言】\n" + str(target_text or "")[:1200] + "\n【引用结束】")


def parse_verdict(txt: str) -> dict | None:
    """解析评审 JSON：score/stars ∈[1,5] 整数、reason ≤60 字；非法 → None。"""
    if not txt:
        return None
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", str(txt).strip())
    m = re.search(r"\{.*\}", t, re.S)
    if not m:
        return None
    try:
        d = json.loads(m.group(0))
    except Exception:  # noqa: BLE001 —— 解析失败按弃权
        return None
    if not isinstance(d, dict):
        return None
    try:
        score = int(d.get("score"))
        stars = int(d.get("stars", score))
    except (TypeError, ValueError):
        return None
    if not (SCORE_MIN <= score <= SCORE_MAX and SCORE_MIN <= stars <= SCORE_MAX):
        return None
    return {"score": score, "stars": stars, "reason": str(d.get("reason", ""))[:60], "version": PROMPT_VERSION}


def swap_pair(a_text: str, b_text: str) -> list:
    """位置交换：两种顺序都评，分数取均值（去位置偏置）。"""
    return [(a_text, b_text), (b_text, a_text)]


def best_of(candidates: list, score_fn) -> tuple:
    """N=3 择优：按 score_fn（零 LLM）打分取最高；同分取自相似度低者（与其它候选差异大）。返回 (text, score, self_sim)。"""
    cands = [c for c in (candidates or []) if str(c or "").strip()]
    if not cands:
        return "", 0.0, 0.0
    scored = sorted(((c, float(score_fn(c))) for c in cands), key=lambda t: -t[1])
    top = scored[0][1]
    ties = [c for c, s in scored if s == top]
    best = scored[0][0]
    if len(ties) > 1:
        def sim(c):
            return max((self_similarity(c, o) for o in cands if o != c), default=0.0)
        ties.sort(key=sim)
        best = ties[0]
    sim = max((self_similarity(best, o) for o in cands if o != best), default=0.0)
    return best, float(score_fn(best)), sim


def aggregate_ratings(ratings: list) -> dict:
    """1–5 星众包：均值/中位数/样本数（无效值丢弃；空→中性）。"""
    vals = [int(r) for r in (ratings or []) if isinstance(r, int) and 1 <= r <= 5]
    if not vals:
        return {"mean": 0.0, "median": 0, "count": 0, "stars": 0}
    mean = round(sum(vals) / len(vals), 2)
    return {"mean": mean, "median": int(statistics.median(vals)), "count": len(vals), "stars": int(round(mean))}
