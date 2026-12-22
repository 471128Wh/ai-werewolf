# -*- coding: utf-8 -*-
"""N22-07 成本仪表盘（v22.0-snap-007，P1）：读 A22-02 cost_ledger／token_usage 聚合＋阈值告警。
契约（纯函数、不抛；空态 → 零值）：
- summary(meta) -> dict：{"prompt", "completion", "calls", "cost", "by_phase": {相位: {...}}}；缺账本 → 零值。
- alert(summary, budget=BUDGET_TOKENS_PER_GAME) -> list[str]：总量 ≥ 预算×ALERT_RATIO 预警、≥ 预算告警、单相位 ≥50% 告警。
- report(meta) -> {"summary", "alerts", "budget"}；消费：web /api/cost；BUDGET 为占位值（项目方按 provider 单价替换）。
接 W22-05 多样性监测：diversity.monitoring_report 另由 profiles 输出。"""
from __future__ import annotations

BUDGET_TOKENS_PER_GAME = 60000  # 占位预算（项目方替换）
ALERT_RATIO = 0.8
PHASE_SHARE = 0.5


def summary(meta: dict) -> dict:
    """账本聚合。输入：eval_meta（或任意含 token_usage/cost_ledger 的 dict）；输出：dict；不抛。"""
    m = meta or {}
    tu = m.get("token_usage") or {}
    led = m.get("cost_ledger") or {}
    by_phase = {ph: {"prompt": int(v.get("prompt", 0) or 0), "completion": int(v.get("completion", 0) or 0), "calls": int(v.get("calls", 0) or 0), "cost": round(float(v.get("cost", 0.0) or 0.0), 4)} for ph, v in led.items()}
    _p, _c, _n = (int(tu.get(k, 0) or 0) for k in ('prompt', 'completion', 'calls'))
    if not (_p + _c) and by_phase:  # 缺 token_usage 时以相位账本为准（账本即用量）
        _p = sum(v['prompt'] for v in by_phase.values()); _c = sum(v['completion'] for v in by_phase.values()); _n = sum(v['calls'] for v in by_phase.values())
    return {"prompt": _p, "completion": _c, "calls": _n, "cost": round(sum(v["cost"] for v in by_phase.values()), 4), "by_phase": by_phase}


def alert(summ: dict, budget: int = BUDGET_TOKENS_PER_GAME) -> list:
    """阈值告警。输入：summary 输出、预算；输出：告警列表；不抛。"""
    total = int((summ or {}).get("prompt", 0)) + int((summ or {}).get("completion", 0))
    out: list = []
    if total >= budget:
        out.append(f"成本告警：{total} token ≥ 预算 {budget}")
    elif total >= budget * ALERT_RATIO:
        out.append(f"成本预警：{total} token ≥ 预算 {budget} 的 {int(ALERT_RATIO * 100)}%")
    for ph, v in ((summ or {}).get("by_phase") or {}).items():
        if total and (v["prompt"] + v["completion"]) / total >= PHASE_SHARE:
            out.append(f"相位告警：{ph} 占总量 {round(100 * (v['prompt'] + v['completion']) / total)}%")
    return out


def report(meta: dict) -> dict:
    """仪表盘报告：summary＋alerts＋budget。输入：eval_meta；输出：dict；不抛。"""
    s = summary(meta)
    return {"summary": s, "alerts": alert(s), "budget": BUDGET_TOKENS_PER_GAME}
