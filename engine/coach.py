# -*- coding: utf-8 -*-
"""N22-09 复盘教练（v22.0-snap-007，P1）：3–5 条可执行改进建议；预算上限；失败→跳过（不影响复盘旧路径）。
契约（零 LLM 调用——调用方经评审通道 ask 取文本后交本模块解析）：
- COACH_ENABLED 默认 False（开关）；COACH_BUDGET 每局最多 1 次调用（budget_used/budget_take/budget_reset）。
- coach_prompt(result, view=None) -> str：rubric——谁/做什么/为什么；只依据复盘结果与公开记录；只回 JSON {"plan": [...]}。
- parse_plan(txt) -> list[str]：JSON 或编号行；条数不在 [3,5] → []（不凑数、不编造）；每条 ≤60 字。
- coach(ask, result, view=None) -> list[str]：预算内取文本→解析；异常/空 → []。
消费：web /api/coach；W22-06 决策对比可附带。"""
from __future__ import annotations
import json
import re

COACH_ENABLED = False
COACH_BUDGET = 1
COACH_ITEMS = (3, 5)
PROMPT_VERSION = "coach-v22.0-snap-007"
_ITEM_CAP = 60
_used = {"calls": 0}
_LINE = re.compile(r"^\s*(?:\d+[.、)]|[-*])\s*(.+)")


def budget_reset() -> None:
    _used["calls"] = 0


def budget_used() -> int:
    return int(_used["calls"])


def budget_take() -> bool:
    if _used["calls"] >= COACH_BUDGET:
        return False
    _used["calls"] += 1
    return True


def coach_prompt(result: dict, view: dict | None = None) -> str:
    """教练 prompt（只依据复盘结果与公开记录）。输入：复盘结果、可选公开记录；输出：提示串；不抛。"""
    brief = {k: result.get(k) for k in ("mvp", "svp", "lvp", "peer_dims", "hard_dims", "self_coaching") if k in (result or {})}
    lines = [f"你是复盘教练（{PROMPT_VERSION}）。只依据下列复盘结果与公开记录，给本局玩家 3–5 条可执行改进建议"
             "（每条 ≤40 字，写清'谁/做什么/为什么'）；不编造记录里没有的事。只输出 JSON：{\"plan\": [\"…\", …]}",
             "复盘结果：" + json.dumps(brief, ensure_ascii=False)[:1500]]
    if view:
        lines.append("公开记录：" + json.dumps(view, ensure_ascii=False)[:800])
    return "\n".join(lines)


def parse_plan(txt) -> list:
    """解析教练输出：JSON {"plan": [...]} 或编号行；条数 ∉ [3,5] → []。输入：文本；输出：列表；不抛。"""
    if not txt:
        return []
    items: list = []
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", str(txt).strip())
    m = re.search(r"\{.*\}", t, re.S)
    if m:
        try:
            d = json.loads(m.group(0))
            items = [str(x) for x in (d.get("plan") or [])] if isinstance(d, dict) else []
        except Exception:  # noqa: BLE001 —— 非法 JSON 退化为行解析
            items = []
    if not items:
        items = [m.group(1) for m in _LINE.finditer(t)]
    items = [x.strip()[:_ITEM_CAP] for x in items if str(x).strip()]
    return items if COACH_ITEMS[0] <= len(items) <= COACH_ITEMS[1] else []


def coach(ask, result: dict, view: dict | None = None) -> list:
    """教练主入口：开关关/预算耗尽/解析失败 → []（跳过）。输入：评审通道 ask、复盘结果、可选公开记录；输出：建议列表；不抛。"""
    if not COACH_ENABLED or ask is None or not budget_take():
        return []
    try:
        txt = ask("coach", [{"role": "user", "content": coach_prompt(result, view)}])
    except Exception:  # noqa: BLE001 —— 教练失败按跳过处理
        return []
    return parse_plan(txt)
