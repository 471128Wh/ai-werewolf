# -*- coding: utf-8 -*-
"""S22-02 结构化输出（v22.0-snap-007）：Action 冻结数据类＋JSON Schema＋归一化＋解析器开关。
契约：
- Action(phase, kind, target|None, text, reason, raw) frozen＋slots；kind ∈ {"target","text","free"}。
- ACTION_SCHEMA：JSON Schema（dict）；validate(d) -> list[str]（零依赖轻量校验：必需字段／未知字段／kind 枚举／target 0..12）。
- normalize_action(d) -> str|None：与 decisions._normalize_action 逐字同口径（F-12 裸号"X号"／X-01 自爆带X号／救／毒X号／不用）。
- Parser 协议：normalize(d, phase) -> str|None。StructuredParser＝normalize_action；RegexParser＝None（回落旧正则路径）。
- default_parser()／install_parser(p)／current_parser()：开关默认 RegexParser——零行为变化；接线在 ports（第15包）与 decisions（第16包）。"""
from __future__ import annotations
from dataclasses import asdict, dataclass
from typing import Protocol

VERB_OF = {"duel": "决斗", "detonate": "自爆", "badge": "移交", "transfer": "移交", "poison": "毒", "knife": "刀", "guard": "守", "learn": "学", "fear": "恐惧", "shoot": "枪"}
TARGET_PHASES = frozenset({"guard", "fear", "seer", "medium", "gargoyle", "dream", "learn", "knife", "gun", "badge", "duel", "detonate", "sheriff_call", "witch", "vote", "sheriff_vote"})
ACTION_SCHEMA: dict = {
    "type": "object",
    "required": ["phase", "kind"],
    "additionalProperties": False,
    "properties": {
        "phase": {"type": "string", "minLength": 1},
        "kind": {"type": "string", "enum": ["target", "text", "free"]},
        "target": {"type": ["integer", "null"], "minimum": 0, "maximum": 12},
        "text": {"type": "string"},
        "reason": {"type": "string"},
        "raw": {"type": "string"},
    },
}


@dataclass(frozen=True, slots=True)
class Action:
    phase: str
    kind: str
    target: int | None = None
    text: str = ""
    reason: str = ""
    raw: str = ""


def _is_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def validate(d) -> list[str]:
    """轻量 schema 校验。输入：dict；输出：错误串列表；不抛。"""
    if not isinstance(d, dict):
        return ["Action 非 dict"]
    errs: list = []
    for k in ACTION_SCHEMA["required"]:
        if k not in d:
            errs.append(f"缺必需字段 {k}")
    for k in d:
        if k not in ACTION_SCHEMA["properties"]:
            errs.append(f"未知字段 {k}")
    if d.get("kind") not in ("target", "text", "free"):
        errs.append(f"kind 非法 {d.get('kind')!r}")
    t = d.get("target")
    if t is not None and not (_is_int(t) and 0 <= t <= 12):
        errs.append(f"target 非 0..12 整数 {t!r}")
    if d.get("kind") == "target" and not _is_int(t):
        errs.append("kind=target 时 target 必须是整数")
    return errs


def from_dict(d, phase: str | None = None) -> Action | None:
    """JSON→Action；不合法 → None（调用方回落规则路径）。"""
    if validate(d):
        return None
    return Action(phase=str(d.get("phase") or phase or ""), kind=str(d.get("kind")), target=d.get("target"), text=str(d.get("text") or ""), reason=str(d.get("reason") or ""), raw=str(d.get("raw") or ""))


def normalize_action(d) -> str | None:
    """决策 JSON 归一化（与 decisions._normalize_action 逐字同口径）。输入：dict；输出：content 或 None；不抛。"""
    if not isinstance(d, dict):
        return None
    act = str(d.get("action") or "").strip().lower()
    tgt = d.get("target")
    tgt_s = str(tgt) if tgt is not None and not isinstance(tgt, bool) else ""
    if act in ("duel", "决斗") and tgt_s:
        return f"决斗{tgt_s}号"
    if act in ("detonate", "自爆"):
        return f"自爆带{tgt_s}号" if tgt_s else "自爆"
    if act in ("badge", "transfer", "移交") and tgt_s:
        return f"移交{tgt_s}号"
    if act in ("save", "救"):
        return "救"
    if act in ("poison", "毒") and tgt_s:
        return f"毒{tgt_s}号"
    if act in ("none", "skip", "不用", "不"):
        return "不用"
    return f"{tgt_s}号" if tgt_s else None


class Parser(Protocol):
    name: str

    def normalize(self, d: dict, phase: str) -> str | None: ...


class StructuredParser:
    """结构化路径：Action 校验通过→to_content；不合法→normalize_action；再失败→None（调用方回落）。"""
    name = "structured"

    def normalize(self, d: dict, phase: str) -> str | None:
        a = from_dict(d, phase)
        if a is not None:
            return to_content(a)
        return normalize_action(d)


class RegexParser:
    """旧路径（默认）：不归一化，交 decisions._normalize_action 与各相位正则处理。"""
    name = "regex"

    def normalize(self, d: dict, phase: str) -> str | None:
        return None


def to_content(a: Action) -> str:
    """Action→既有解析口径文本（"X号"／动词短语／自由文本）。"""
    if a.kind == "target":
        return f"{a.target}号" if a.target else ""
    return a.text


def to_json(a: Action) -> dict:
    return asdict(a)


_parser: Parser = RegexParser()


def default_parser() -> Parser:
    return RegexParser()


def install_parser(p: Parser) -> None:
    """切换解析器（S22-02 开关；默认 RegexParser）。"""
    global _parser
    _parser = p


def current_parser() -> Parser:
    return _parser
