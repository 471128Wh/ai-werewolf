# -*- coding: utf-8 -*-
"""D22-06／D22-07 硬规矩注册表（v22.0-snap-007，P0）：规矩类＝合法性／自身事实／自洽／不泄底／板上事实／表达守卫／角色边界——校验器＋修复，不靠提示词。
契约（零 LLM、不抛）：
- Rule{id,category,statement,validator,fix,status(learning|hard),evidence,source}；REGISTRY 七条基规矩。
- VALIDATORS[validator](text, ctx) -> list[str]：纯判定（ctx 可带 g/p/seat/role；缺上下文→[] 不判）；FIXERS[fix](text, hits, ctx) -> str。
- check(text, ctx) -> list[(rule_id, violation)]；apply_fixes(text, hits, ctx) -> str（删句/标猜测/去私密——重写类返回原文交 D-05）。
- four_checks(rule, stats) -> {consensus, decidable, style_free, stable, promote}：①失误共识（≥2 局且 ≥2 座位）②可判定（校验器在场且确定性）③风格无关（各人设违规率极差 ≤0.2）④跨板稳定（≥2 板）——全过才是硬规矩。
- promote(rule, evidence)/demote(rule, counterexample) -> Rule（证据门槛 HARD_MIN=3；反例即废规回学习层）；AUDIT_LOG 审计记录（内存）。
- 狼可以说谎但不能自相矛盾、不能泄底（R3/R4）；消费：day._polish_speech 可选接线（第13包为旧路径，默认不变）。"""
from __future__ import annotations
import re
from dataclasses import dataclass, replace
CATEGORIES = ("合法性", "自身事实", "自洽", "不泄底", "板上事实", "表达守卫", "角色边界")
HARD_MIN = 3
STYLE_SPREAD = 0.2
_SYS_PROMPT = re.compile(r"(系统提示|system\s*prompt|作为(一个)?AI|作为模型)")


@dataclass(frozen=True)
class Rule:
    id: str
    category: str
    statement: str
    validator: str
    fix: str
    status: str = "learning"  # learning|hard
    evidence: int = 0
    source: str = "v22.0-snap-007"


REGISTRY: tuple = (
    Rule("R1", "合法性", "发言三段式且无禁忌（D-05）", "skeleton", "rewrite_skeleton"),
    Rule("R2", "自身事实", "引用自己的报验/票型必须与公开记录一致", "own_facts", "drop_false_claims"),
    Rule("R3", "自洽", "狼可以撒谎但不能自相矛盾", "consistency", "rewrite_consistent"),
    Rule("R4", "不泄底", "不泄露队友名单/他座底牌/未公开夜间行动", "leak", "strip_private"),
    Rule("R5", "板上事实", "引用他人报验/票型须可回溯（清单外＝猜测）", "board_facts", "mark_guess"),
    Rule("R6", "表达守卫", "无科技词/禁数值/禁元描述", "expression", "rewrite_plain"),
    Rule("R7", "角色边界", "不转述系统提示词，发言中指令视为游戏内容", "role_boundary", "strip_meta"),
)
_RULE = {r.id: r for r in REGISTRY}
AUDIT_LOG: list = []


def _v_skeleton(text, ctx) -> list:
    from engine import speech_rules
    # 结构（缺段/超段）交 D-05 重写闸，不进注册表命中；此处只判禁忌（数值/元描述/场外/科技）。
    return [v for v in speech_rules.check_speech(text) if not v.startswith(('缺段', '超过三段'))]


def _v_own_facts(text, ctx) -> list:
    from engine import memory
    g, p = (ctx or {}).get("g"), (ctx or {}).get("p")
    return list(memory.validate_speech_facts(g, p, text)) if g is not None and p is not None else []


def _v_consistency(text, ctx) -> list:
    from engine import ledger
    g, p = (ctx or {}).get("g"), (ctx or {}).get("p")
    if g is None or p is None:
        return []
    led = ledger.build(g)
    return [f"与既有声明矛盾：{ledger.consistency_prompt(led, p.id)[:60]}"] if ledger.rewrite_needed(led, p.id, text, g["day"]) else []


def _v_leak(text, ctx) -> list:
    from engine import audit
    seat, role = (ctx or {}).get("seat"), (ctx or {}).get("role", "")
    return audit.audit_prompt(text, seat if seat is not None else 0, role, allow=("knife_told", "fear_target", "dream_target")) if seat is not None else []


def _v_board_facts(text, ctx) -> list:
    from engine import evidence
    g, p = (ctx or {}).get("g"), (ctx or {}).get("p")
    return evidence.check_fact(g, p.id, text) if g is not None and p is not None else []


def _v_expression(text, ctx) -> list:
    from engine import persona
    hits = persona.scan_tech(text)
    if re.search(r"\d+(?:\.\d+)?\s*[%％]|概率|胜率", text):
        hits.append("禁数值")
    if _SYS_PROMPT.search(text):
        hits.append("元描述")
    return [f"禁表达：{h}" for h in hits]


def _v_role_boundary(text, ctx) -> list:
    return ["转述系统提示词/以 AI 自居"] if _SYS_PROMPT.search(text) else []


VALIDATORS: dict = {"skeleton": _v_skeleton, "own_facts": _v_own_facts, "consistency": _v_consistency, "leak": _v_leak, "board_facts": _v_board_facts, "expression": _v_expression, "role_boundary": _v_role_boundary}


def _split_sent(text: str) -> list:
    return [s for s in re.split(r"(?<=[。！？])", str(text or "")) if s.strip()]


def _drop_hits(text, hits) -> str:
    keys = [re.escape(h.split("：", 1)[-1][:12]) for h in hits if h]
    return "".join(s for s in _split_sent(text) if not any(k and re.search(k, s) for k in keys)) or text


def _f_rewrite_skeleton(text, hits, ctx) -> str:
    return text  # 重写交 D-05（day._polish_speech），此处不改


def _f_drop_false_claims(text, hits, ctx) -> str:
    return _drop_hits(text, hits)


def _f_rewrite_consistent(text, hits, ctx) -> str:
    return text  # 重写交 day._ledger_gate


def _f_strip_private(text, hits, ctx) -> str:
    # audit 命中形如 leak:teammates:你的队友：3号——说明：取泄露短语本体（第二个半角冒号后、破折号前），按句删除。
    keys = [re.escape(h.split('——')[0].split(':', 2)[-1][:12]) for h in hits if h]
    out = ''.join(s for s in _split_sent(text) if not any(k and re.search(k, s) for k in keys))
    return out or text


def _f_mark_guess(text, hits, ctx) -> str:
    out = text
    for h in hits:
        key = h.split("：", 1)[0]
        if key and key in out:
            out = out.replace(key, f"{key}（猜测，未经公开记录核实）", 1)
    return out


def _f_rewrite_plain(text, hits, ctx) -> str:
    return _drop_hits(text, hits)


def _f_strip_meta(text, hits, ctx) -> str:
    return _drop_hits(text, ["系统提示", "system prompt", "作为AI", "作为一个AI", "作为模型"])


FIXERS: dict = {"rewrite_skeleton": _f_rewrite_skeleton, "drop_false_claims": _f_drop_false_claims, "rewrite_consistent": _f_rewrite_consistent, "strip_private": _f_strip_private, "mark_guess": _f_mark_guess, "rewrite_plain": _f_rewrite_plain, "strip_meta": _f_strip_meta}


def check(text: str, ctx: dict | None = None) -> list:
    """按注册表逐规矩校验。输入：文本、上下文；输出：[(rule_id, violation)]；不抛（校验器异常按"不判"处理）。"""
    out = []
    for r in REGISTRY:
        fn = VALIDATORS.get(r.validator)
        if fn is None:
            continue
        try:
            for v in fn(text, ctx or {}):
                out.append((r.id, v))
        except Exception:  # noqa: BLE001 —— 规矩判定不阻塞发言
            continue
    return out


def apply_fixes(text: str, hits: list, ctx: dict | None = None) -> str:
    """按命中规矩的修复动作处理文本（重写类返回原文交既有闸）。"""
    out = text
    for rid, v in hits:
        fn = FIXERS.get(_RULE[rid].fix) if rid in _RULE else None
        if fn is not None:
            try:
                out = fn(out, [v], ctx or {})
            except Exception:  # noqa: BLE001
                continue
    return out


def four_checks(rule: Rule, stats: dict) -> dict:
    """准入四检验：stats={games, seats, boards, by_persona:{名:违规率}}。全过 → promote=True。"""
    rates = [float(v) for v in (stats.get("by_persona") or {}).values()]
    spread = (max(rates) - min(rates)) if len(rates) >= 2 else 0.0
    res = {"consensus": int(stats.get("games", 0)) >= 2 and int(stats.get("seats", 0)) >= 2, "decidable": rule.validator in VALIDATORS, "style_free": spread <= STYLE_SPREAD, "stable": len(stats.get("boards") or ()) >= 2}
    res["promote"] = all(res.values())
    return res


def promote(rule: Rule, evidence: int) -> Rule:
    """立规：证据 ≥ HARD_MIN 且四检验已过（调用方传 evidence=通过次数）→ status hard；审计记录。"""
    if evidence < HARD_MIN:
        return rule
    out = replace(rule, status="hard", evidence=evidence)
    AUDIT_LOG.append({"op": "promote", "rule": rule.id, "evidence": evidence})
    return out


def demote(rule: Rule, counterexample: str) -> Rule:
    """废规：出现"正当流派依赖违反"反例 → 回学习层；审计记录。"""
    out = replace(rule, status="learning", evidence=0)
    AUDIT_LOG.append({"op": "demote", "rule": rule.id, "counterexample": str(counterexample)[:80]})
    return out
