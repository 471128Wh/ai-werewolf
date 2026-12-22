# -*- coding: utf-8 -*-
"""N22-01 自动对弈与评估流水线（v22.0-snap-007，P1）：跑 N 局并聚合指标；回归对比表；只读（不写跨局档案）。
默认走 scripts.smoke.FakeDecider（零 key 可跑）；真实 LLM 由项目方经 ports.install(decisions) 注入后 --llm。
用法：
  python scripts/selfplay.py --n 12 --seed 100 --board classic --out report.json
  python scripts/selfplay.py --n 8 --scenario 首夜双死 --seats 3,7 --compare baseline.json
指标（≥8）：games／valid／good_win_rate／avg_days／llm_calls／retries／violations／fallback／rejects／fraud／tpl／tok。"""
from __future__ import annotations
import argparse
import json
import pathlib
import sys
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from engine import state, ports, scoring  # noqa: E402
import config  # noqa: E402
METRICS: tuple = ("games", "valid", "good_win_rate", "avg_days", "llm_calls", "retries", "violations", "fallback", "rejects", "fraud", "tpl", "tok")


def run(n: int = 12, seed0: int = 100, board: str | None = None, human_seats: list | None = None, scenario: str | None = None, decider=None) -> dict:
    """跑 N 局并聚合。输入：局数/起始种子/板/人类座位列表/场景/可选决策层；输出：{"rows", "agg"}；不写档案。"""
    if decider is None:
        from scripts.smoke import FakeDecider
        decider = FakeDecider()
    ports.install_fake(decider)
    rows: list = []
    try:
        for i in range(n):
            bid = board or list(config.BOARDS)[i % len(config.BOARDS)]
            hs = None if not human_seats else human_seats[i % len(human_seats)]
            if scenario:
                from engine import scenarios
                g = scenarios.build(scenario, board_id=bid, human_seat=hs, seed=seed0 + i)
            else:
                g = state.new_game(board_id=bid, human_seat=hs, rotation_seed=seed0 + i)
            state.run_game(g, None)  # 不调 meta/database record：只读
            em = g["eval_meta"]
            a = scoring.build_archive(g)
            rows.append({
                "board": g.board_id, "winner": g.winner, "days": g["day"],
                "llm_calls": int(em.get("llm_calls", 0) or 0), "retries": int(em.get("llm_retries", 0) or 0),
                "violations": int(em.get("vote_violations", 0) or 0), "fallback": len(em.get("fallback_seats", []) or []),
                "rejects": sum(1 for e in em.get("events", []) or [] if e.get("kind") == "schema_reject"),
                "fraud": sum(scoring.claim_conflicts(a, p.id) for p in g.players),
                "tpl": round(sum(scoring.template_score(a, p.id) for p in g.players) / max(1, len(g.players)), 1),
                "tok": int((em.get("token_usage") or {}).get("prompt", 0) or 0) + int((em.get("token_usage") or {}).get("completion", 0) or 0)})
    finally:
        ports.reset()
    return {"rows": rows, "agg": aggregate(rows)}


def aggregate(rows: list) -> dict:
    """聚合 ≥8 指标（均值口径；n=0 防除零）。"""
    n = len(rows) or 1
    valid = [r for r in rows if r["winner"]]
    good = sum(1 for r in valid if r["winner"] == "好人")
    agg = {"games": len(rows), "valid": len(valid), "good_win_rate": round(good / len(valid), 2) if valid else 0.0, "avg_days": round(sum(r["days"] for r in rows) / n, 1)}
    for k in ("llm_calls", "retries", "violations", "fallback", "rejects", "fraud", "tpl", "tok"):
        agg[k] = round(sum(r[k] for r in rows) / n, 1)
    return {k: agg[k] for k in METRICS}


def compare(base: dict, now: dict) -> list:
    """回归对比表：指标｜基线｜当前｜Δ（缺基线指标 → None）。"""
    return [{"metric": k, "base": (base or {}).get(k), "now": (now or {}).get(k), "delta": (round((now or {}).get(k) - base[k], 2) if (base or {}).get(k) is not None and (now or {}).get(k) is not None else None)} for k in METRICS]


def main() -> int:
    ap = argparse.ArgumentParser(description="自动对弈与评估流水线（只读）")
    ap.add_argument("--n", type=int, default=12)
    ap.add_argument("--seed", type=int, default=100)
    ap.add_argument("--board", default=None)
    ap.add_argument("--seats", default=None, help="逗号分隔的人类座位列表（轮转；空＝无人类）")
    ap.add_argument("--scenario", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--compare", default=None)
    ap.add_argument("--llm", action="store_true", help="注入真实 decider（需 key）")
    a = ap.parse_args()
    decider = None
    if a.llm:
        from agents import decisions
        decider = decisions
    seats = [int(x) for x in a.seats.split(",") if x.strip().isdigit()] if a.seats else None
    rep = run(a.n, a.seed, a.board, seats, a.scenario, decider)
    print(f"{'指标':<16}{'值':>10}")
    for k in METRICS:
        print(f"{k:<16}{rep['agg'][k]:>10}")
    if a.compare:
        base = json.loads(pathlib.Path(a.compare).read_text(encoding="utf-8")).get("agg", {})
        print(f"\n{'指标':<16}{'基线':>10}{'当前':>10}{'Δ':>8}")
        for row in compare(base, rep["agg"]):
            print(f"{row['metric']:<16}{str(row['base']):>10}{str(row['now']):>10}{str(row['delta']):>8}")
    if a.out:
        pathlib.Path(a.out).write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
