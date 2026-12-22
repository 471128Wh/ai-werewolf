# -*- coding: utf-8 -*-
"""C22-02 谎言账本 ClaimLedger（v22-0-snap-007，P0）：每座位公开声明账本（身份/查验/投票承诺）；狼后续发言须一致；好人被证伪触发"矛盾"提示。
契约（纯函数、零 LLM、不抛）：
- build(g) -> ClaimLedger：entries（经 evidence.build_claims 绑定 eid）＋by_pid＋sheet。
- contradictions(ledger) -> list[dict]：同座位身份声明冲突／同目标查验结果冲突／票型承诺与实际票不符（狼声明矛盾＝0 的度量口径）。
- consistency_prompt(ledger, pid) -> str：狼侧提醒"你此前的公开声明…后续发言须一致"（好人亦给，口径同）；空串＝无声明。
- contradiction_note(ledger, pid, role) -> str：好人被证伪提示（狼不提示——狼可撒谎但不可自相矛盾）。
- rewrite_needed(ledger, pid, text, day) -> bool：新发言与既有身份/查验声明矛盾 → 触发重写（day 第13包接线）。
- fraud_count(ledger) -> dict[int,int]：每座位被证伪次数（speech_score 第14包消费）。
账本缺失→跳过校验并记日志（接线方处理）；依赖 C22-01/C22-03。"""
from __future__ import annotations
import re
from dataclasses import dataclass, field
import config
from engine import evidence as E

_ID_CONFLICT = re.compile(r"我(?:就|其实|真的|是)?(?:一名|一个)?(\S{2,4})")


@dataclass
class Entry:
    pid: int
    day: int
    kind: str
    value: str
    target: int | None
    snippet: str
    eid: str | None


@dataclass
class ClaimLedger:
    entries: list = field(default_factory=list)
    by_pid: dict = field(default_factory=dict)
    sheet: list = field(default_factory=list)


def build(g) -> ClaimLedger:
    """账本构建。输入：g；输出：ClaimLedger；不抛。"""
    sheet = E.fact_sheet(g)
    led = ClaimLedger(sheet=sheet)
    for c in E.build_claims(g, sheet):
        e = Entry(c.pid, c.day, c.kind, c.value, c.target, c.snippet, c.eid)
        led.entries.append(e)
        led.by_pid.setdefault(c.pid, []).append(e)
    return led


def _vote_facts(led: ClaimLedger) -> dict:
    return {(f["pid"], f["day"]): f["target"] for f in led.sheet if f["kind"] == "票型"}


def contradictions(led: ClaimLedger) -> list[dict]:
    """矛盾清单。输入：账本；输出：list[{pid,kind,detail,day}]；不抛。"""
    out: list[dict] = []
    votes = _vote_facts(led)
    for pid, es in led.by_pid.items():
        roles = {e.value for e in es if e.kind == "身份"}
        if len(roles) > 1:
            out.append({"pid": pid, "kind": "身份", "detail": "→".join(sorted(roles)), "day": max(e.day for e in es)})
    seen: dict = {}
    for e in led.entries:
        if e.kind != "查验":
            continue
        prev = seen.get((e.pid, e.target))
        if prev and prev.value != e.value:
            out.append({"pid": e.pid, "kind": "查验", "detail": f"验{e.target}号前后不一：{prev.value}→{e.value}", "day": e.day})
        seen[(e.pid, e.target)] = e
    for e in led.entries:
        if e.kind == "票型" and e.target is not None and (e.pid, e.day) in votes and votes[(e.pid, e.day)] != e.target:
            out.append({"pid": e.pid, "kind": "票型", "detail": f"D{e.day}承诺投{e.target}号，实际投{votes[(e.pid, e.day)]}号", "day": e.day})
    return out


def fraud_count(led: ClaimLedger) -> dict:
    """每座位矛盾次数。"""
    out: dict = {}
    for c in contradictions(led):
        out[c["pid"]] = out.get(c["pid"], 0) + 1
    return out


def consistency_prompt(led: ClaimLedger, pid: int) -> str:
    """发言一致性提醒（狼与好人同口径）。输入：账本、座位；输出：提示串或 ""；不抛。"""
    es = led.by_pid.get(pid) or []
    if not es:
        return ""
    parts = [f"D{e.day}:{e.value}" + (f"→{e.target}号" if e.target is not None else "") for e in es if e.kind in ("身份", "查验")]
    if not parts:
        return ""
    return "【你此前的公开声明】" + "；".join(parts[-4:]) + "——后续发言必须与之一致（狼可以撒谎，但不能自相矛盾）。"


def contradiction_note(led: ClaimLedger, pid: int, role: str) -> str:
    """好人被证伪提示；狼不提示。输入：账本、座位、底牌；输出：提示串或 ""；不抛。"""
    if role in config.WOLF_ROLE_NAMES:
        return ""
    cs = [c for c in contradictions(led) if c["pid"] == pid]
    if not cs:
        return ""
    return "⚠️你此前的声明与公开记录不符：" + "；".join(f"{c['kind']}·{c['detail']}" for c in cs[-3:]) + "——发言前先解释这个矛盾。"


def rewrite_needed(led: ClaimLedger, pid: int, text: str, day: int) -> bool:
    """新发言与既有声明矛盾即需重写。输入：账本、座位、新文本、天；输出：bool；不抛。"""
    es = led.by_pid.get(pid) or []
    if not es:
        return False
    old_roles = {e.value for e in es if e.kind == "身份"}
    old_checks = {e.target: e.value for e in es if e.kind == "查验"}
    for c in E.extract_claims(pid, text, day):
        if c.kind == "身份" and old_roles and c.value not in old_roles:
            return True
        if c.kind == "查验" and c.target in old_checks and old_checks[c.target] != c.value:
            return True
    return False
