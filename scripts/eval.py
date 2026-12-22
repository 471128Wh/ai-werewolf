# -*- coding: utf-8 -*-
"""评测：跑 N 局无人类对局，汇总基线指标。
第一AI v14/v16 精华：无效局剔除、vote_intent 一致率、vote_violations、knife_results 刀口击杀率、fallback_seats 可观测性。
修复保留：每局局终沉淀恩怨（record_game，B-02 幂等）＋recall.absorb 接线。
v1.2 D-03：有 key 时每局终调 farewell_notes（终局印象入档；无 key 跳过不崩）。
v1.2 G-02：汇总 token_usage 均值（provider 缺 usage 字段时为 0）。
v21.0 snap-004：顺手修 12——n=0 防除零；X-09——ports.install(decisions)（此前生产入口从未注入 decider）；
E-02/E-03——每局 database.record_game＋learning.absorb_game_errors（画像与失误库），rows 增 rejects 列（schema 拒绝事件数）。
v22.0-snap-007（阶段 7）：rows 增 fraud（声明矛盾总数，scoring.claim_conflicts）与 tpl（模板化均分，scoring.template_score）两列。
用法：python scripts/eval.py 24"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from engine import state, meta, recall, ports, database, learning, scoring  # noqa: E402
import config  # noqa: E402


def run(n=12, seed0=100):
    from agents import decisions
    ports.install(decisions)  # X-09：生产入口注入
    rows = []
    db = database.load()
    for i in range(n):
        g = state.new_game(board_id=list(config.BOARDS)[i % len(config.BOARDS)], human_seat=None, rotation_seed=seed0 + i)
        state.run_game(g, None)
        recall.absorb(g)
        meta.record_game(g)  # B-02：幂等，多路径调用安全
        db = database.record_game(g)  # E-02：结构化入库
        learning.absorb_game_errors(db, g)  # E-03：失误库
        if config.API_KEY:  # D-03：终局印象（需真实 LLM）
            decisions.farewell_notes(g)
        em = g["eval_meta"]
        tu = em.get("token_usage", {})
        a = scoring.build_archive(g)  # v22：扩展维原料（声明矛盾／模板化）
        rows.append({
            "seed": seed0 + i, "board": g.board_id, "days": g["day"], "winner": g.winner,
            "llm": em.get("llm_calls", 0), "retries": em.get("llm_retries", 0),
            "viol": em.get("vote_violations", 0), "fallback": len(em.get("fallback_seats", [])),
            "grudge": sum(1 for r in g.belief_reasons.values() for x in r.values() if "旧怨" in str(x)),
            "claims": em.get("claims", 0), "contra": em.get("contradictions", 0),
            "rejects": len(em.get("events", [])),  # E-01#3：schema 拒绝事件
            "fraud": sum(scoring.claim_conflicts(a, p.id) for p in g.players),  # v22：声明矛盾总数
            "tpl": round(sum(scoring.template_score(a, p.id) for p in g.players) / max(1, len(g.players)), 1),  # v22：模板化均分
            "tok": tu.get("prompt", 0) + tu.get("completion", 0),
        })
    database.save(db)
    return rows


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 12
    rows = run(n)
    valid = [r for r in rows if r["winner"]]
    print(f"{'seed':>5} {'板':<14} {'天':>3} {'胜方':>4} {'LLM':>4} "
          f"{'重试':>4} {'违规':>4} {'回退':>4} {'旧怨':>4} {'声明':>4} {'矛盾':>4} {'拒绝':>4} {'矛盾2':>5} {'模板':>5} {'token':>7}")
    for r in rows:
        print(f"{r['seed']:>5} {r['board']:<14} {r['days']:>3} {str(r['winner']):>4} "
              f"{r['llm']:>4} {r['retries']:>4} {r['viol']:>4} {r['fallback']:>4} "
              f"{r['grudge']:>4} {r['claims']:>4} {r['contra']:>4} {r['rejects']:>4} {r['fraud']:>5} {r['tpl']:>5} {r['tok']:>7}")
    avg = lambda k: (sum(r[k] for r in rows) / len(rows)) if rows else 0.0  # noqa: E731 —— 顺手修 12：n=0 防除零
    good = sum(1 for r in valid if r["winner"] == "好人")
    print(f"\n均值: LLM {avg('llm'):.0f} 重试 {avg('retries'):.1f} 违规 {avg('viol'):.1f} "
          f"回退 {avg('fallback'):.1f} 旧怨 {avg('grudge'):.1f} 声明 {avg('claims'):.1f} 矛盾 {avg('contra'):.1f} "
          f"拒绝 {avg('rejects'):.1f} 矛盾2 {avg('fraud'):.1f} 模板 {avg('tpl'):.1f} token {avg('tok'):.0f}")
    print(f"无效局: {len(rows) - len(valid)}；好人胜率: {good / len(valid):.0%}" if valid else "有效局: 0")


if __name__ == "__main__":
    main()
