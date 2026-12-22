# -*- coding: utf-8 -*-
"""N22-04／W22-05 玩家档案、排行榜与私密面板可视化（v22.0-snap-007，P1）。
契约（零 LLM、只读、不抛）：
- leaderboard(db, top=10) -> list[dict{rank,name,games,win_rate,mvp,review_acc}]：按胜率（样本≥1）降序；空库→[]（空态页）。
- profile_page(db, name) -> dict|None：games/wins/roles/dims/tactics/call_power/errors 计数；无档案→None。
- diversity_report(g) -> dict：D22-09 多样性指数（StyleVector 来自人设卡/配置；接 N22-07 监测）。
- svg_bars(items, width=300) -> str：纯函数 SVG 条形图（无脚本；文本转义）。
- evolution_log_of(names=None) -> list：N22-10 演化日志尾部（data/evolution.json；缺→[]）。
- readings_about(g, seat) -> list：各 AI 座位对 seat 的读法（C22-05；"含对人类的读法"）。
- private_viz(g, me) -> dict：{diversity, diversity_svg, evolution, readings, readings_svg}。"""
from __future__ import annotations
import html
import json
import pathlib
import config
from engine import database, diversity, logic, lessons, board as B
ROOT = pathlib.Path(__file__).resolve().parents[1]
EVOLUTION_PATH = ROOT / "data" / "evolution.json"


def leaderboard(db: dict, top: int = 10) -> list:
    rows = []
    for name, p in (db.get("profiles") or {}).items():
        games = int(p.get("games", 0) or 0)
        if games:
            rows.append({"name": name, "games": games, "wins": int(p.get("wins", 0) or 0), "mvp": int(p.get("mvp", 0) or 0), "review_acc": float(p.get("review_acc", 0.0) or 0.0), "win_rate": round(100 * int(p.get("wins", 0) or 0) / games)})
    rows.sort(key=lambda r: (-r["win_rate"], -r["games"], r["name"]))
    return [dict(r, rank=i + 1) for i, r in enumerate(rows[:top])]


def profile_page(db: dict, name: str) -> dict | None:
    p = database.profile(db, name)
    if not p:
        return None
    return {"name": name, "games": p.get("games", 0), "wins": p.get("wins", 0), "roles": p.get("roles", [])[-10:], "dims": p.get("dims", {}), "tactics": p.get("tactics", {}), "call_power": p.get("call_power", {}), "mvp": p.get("mvp", 0), "svp": p.get("svp", 0), "lvp": p.get("lvp", 0), "errors": len(database.errors_of(db, name))}


def diversity_report(g) -> dict:
    vs = [lessons.style_vector_of(g.personas.get(p.id) or {}, g.personas.get(p.id)) for p in g.players if not p.human]
    names = [(g.personas.get(p.id) or {}).get("name", str(p.id)) for p in g.players if not p.human]
    return diversity.monitoring_report(vs, names)


def svg_bars(items: list, width: int = 300) -> str:
    """SVG 条形图：items=[(label, value)]，value∈[0,1]；转义标签；无脚本。"""
    if not items:
        return "<svg xmlns='http://www.w3.org/2000/svg' width='320' height='20'><text x='4' y='14'>（无数据）</text></svg>"
    h = 18 * len(items) + 6
    parts = [f"<svg xmlns='http://www.w3.org/2000/svg' width='{width + 110}' height='{h}' role='img' aria-label='条形图'>"]
    for i, (label, v) in enumerate(items[:20]):
        w = int(max(0.0, min(1.0, float(v))) * width)
        y = 4 + 18 * i
        parts.append(f"<text x='4' y='{y + 12}' font-size='12'>{html.escape(str(label))}</text>"
                     f"<rect x='110' y='{y}' width='{w}' height='14' fill='#36c'/><text x='{115 + w}' y='{y + 12}' font-size='12'>{float(v):.2f}</text>")
    parts.append("</svg>")
    return "".join(parts)


def evolution_log_of(names: list | None = None) -> list:
    if not EVOLUTION_PATH.exists():
        return []
    try:
        log = (json.loads(EVOLUTION_PATH.read_text(encoding="utf-8")) or {}).get("log", [])
    except Exception:  # noqa: BLE001 —— 坏日志回空
        return []
    if names:
        log = [x for x in log if x.get("name") in set(names)]
    return log[-30:]


def readings_about(g, seat: int) -> list:
    """各 AI 座位对 seat 的读法（含对人类的读法）。"""
    bd = B.build(g)
    out = []
    for p in g.players:
        if p.human or p.id == seat:
            continue
        out += logic.generate(g, p, seat, bd, None)
    return out


def private_viz(g, me) -> dict:
    rep = diversity_report(g)
    return {"diversity": rep, "diversity_svg": svg_bars([(n, 1.0) for n in []]) or svg_bars([("多样性指数", rep["diversity_index"]), ("收敛告警", 1.0 if rep["converged"] else 0.0)]),
            "evolution": evolution_log_of([(g.personas.get(p.id) or {}).get("name") for p in g.players if not p.human]),
            "readings": logic.render_table(readings_about(g, me.id)),
            "readings_svg": svg_bars([(f"{r.target}号·{r.logic}", r.weight) for r in readings_about(g, me.id)][:10])}
