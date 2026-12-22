# -*- coding: utf-8 -*-
"""A-05 行动/状态 schema（v21.0 snap-004 层 1）：纯 Python 校验，零依赖、零 LLM、engine 内零反向 import。
契约（Q-05）：
- validate_action(phase, content) -> (ok, reason)：相位规则表 RULES／目标相位 TARGET_PHASES；
  未知相位（自由文本：last_words/发言/idiot_speech 等）不校验，返回 (True, "")；不抛。
- validate_snapshot(snap) -> (ok, reason)：G-03 决策快照字段齐全性（SNAPSHOT_FIELDS）；不抛。
- reject(g, phase, actor, raw, reason) -> reason：非法输入记事件（glog kind="schema_reject"）并返回原因，
  调用方按"未给合法目标"处理（可选行动＝跳过；强制行动＝重问）——"非法输入被拒绝并记日志"。
- 消费者：D-05 输出校验、C-01 夜聊、E 组复盘字段、night/day 行动入口（接线点见 day.py/night.py）。
- 设计：正则规则表，不引入 jsonschema 依赖；规则改动只改本文件；seat 口径 1..12、可带"号"。
- 声明口径：人类自由文本不作硬拒绝（重问循环兜底），schema 对人类只"记事件"；AI 归一化输出不合法即按解析失败处理。"""
from __future__ import annotations
import re
from engine import glog

_SEAT = r"(?:[1-9]|1[0-2])(?:号)?"
_SEAT_RE = re.compile(rf"^{_SEAT}$")
TARGET_PHASES = frozenset({"guard", "fear", "seer", "medium", "gargoyle", "dream", "learn", "knife"})
RULES: dict[str, str] = {
    "vote": rf"^\s*{_SEAT}\s*[|｜]\s*\S+",
    "sheriff_vote": rf"^\s*{_SEAT}\s*[|｜]\s*\S+",
    "witch": rf"^(?:救|不用|毒\s*{_SEAT})",
    "gun": rf"^(?:压枪|{_SEAT})",
    "badge": rf"^(?:撕徽|移交\s*{_SEAT})",
    "duel": rf"^(?:不决斗|决斗\s*{_SEAT})",
    "detonate": rf"^(?:自爆|不自爆|自爆(?:带|带走)\s*{_SEAT})",
    "election": r"^(?:上|不上)",
    "withdraw": r"^(?:退|留)",
    "sheriff_call": r"^(?:0|[1-9]|1[0-2])",
    "speech_dir": r"^(?:左|右)",
}
_COMPILED = {k: re.compile(v) for k, v in RULES.items()}
SNAPSHOT_FIELDS = glog.SNAPSHOT_FIELDS  # 单源：字段定义在 glog


def validate_action(phase: str, content) -> tuple[bool, str]:
    """行动校验。输入：相位、决策原文；输出：(ok, reason)；不抛。
    目标相位＝纯座位；规则相位＝RULES 正则；未知相位不校验。"""
    c = "" if content is None else str(content).strip()
    if phase in TARGET_PHASES:
        ok = _SEAT_RE.match(c) is not None
    elif phase in _COMPILED:
        ok = _COMPILED[phase].match(c) is not None
    else:
        return True, ""
    return (True, "") if ok else (False, f"非法输入[{phase}] {c[:40]!r}")


def validate_snapshot(snap: object) -> tuple[bool, str]:
    """快照校验：dict 且 SNAPSHOT_FIELDS 齐全、state 为 dict；不抛。"""
    if not isinstance(snap, dict):
        return False, "快照非 dict"
    missing = [f for f in SNAPSHOT_FIELDS if f not in snap]
    if missing:
        return False, f"快照缺字段 {missing}"
    if not isinstance(snap["state"], dict):
        return False, "state 非 dict"
    return True, ""


def reject(g, phase: str, actor: int, raw, reason: str) -> str:
    """非法输入记事件（schema_reject）并返回原因；调用方据此按未给合法目标处理。不抛。"""
    glog.log_event(g, "schema_reject", actor, phase=phase, raw=raw, reason=reason)
    return reason
