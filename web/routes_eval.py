# -*- coding: utf-8 -*-
"""评测与档案路由：判读可视化/决策对照/导出/排行榜/画像/成本/规则/教练/场景/众包评分。（自 web/app.py 拆出，URL 与响应不变）。共享一局经 web.state.S 在调用时读取。"""
from __future__ import annotations
import json
import pathlib
import sys
import threading
import time
from flask import Flask, Response, jsonify, request, stream_with_context  # noqa: E402
from engine import state, meta, recall, ports, database, learning, glog  # noqa: E402
from engine import timeline, replay, export as exporter, profiles, coach, counterfactual, debug as debugkit  # noqa: E402
from engine import workshop, scenarios, cost, commentary, judge, logic  # noqa: E402
from engine.types import by_id  # noqa: E402
import comm  # noqa: E402
import config  # noqa: E402
from flask import Blueprint
from web.pages import _page
from web.state import S
bp = Blueprint("eval", __name__)


@bp.route("/api/private_viz")
def api_private_viz():
    """W22-05 私密面板可视化：演化日志／多样性指数＋SVG／读法表（含对人类的读法）。只读。"""
    if S.GAME is None:
        return jsonify({"error": "对局未开始"})
    return jsonify(profiles.private_viz(S.GAME, by_id(S.GAME, config.HUMAN_SEAT)))


@bp.route("/api/compare")
def api_compare():
    """W22-06／N22-14：反事实分支——副本上推进（只读不写回、N 步上限）；CF_ON 默认 False。"""
    if not S.CF_ON or S.GAME is None:
        return jsonify({"compare": "disabled" if not S.CF_ON else "对局未开始"})
    seat = request.args.get("seat", default=config.HUMAN_SEAT, type=int)
    ov = request.args.get("override", "")
    base = {"decisions": glog.query(S.GAME, actor=seat), "winner": S.GAME.winner, "days": S.GAME["day"]}
    alt = counterfactual.branch(S.GAME, seat, ov)
    return jsonify({"baseline": base, "branch": alt, "view": timeline.compare_decisions(base["decisions"], alt.get("decisions", []))})


@bp.route("/api/export/<fmt>")
def api_export(fmt: str):
    """N22-03：三导出（json／html／markdown）＋脱敏；只读。"""
    if S.GAME is None:
        return jsonify({"error": "对局未开始"})
    if fmt == "json":
        return Response(exporter.to_json(S.GAME), mimetype="application/json")
    if fmt == "html":
        return Response(exporter.to_html(S.GAME), mimetype="text/html")
    if fmt == "md":
        return Response(exporter.to_markdown(S.GAME), mimetype="text/markdown")
    return jsonify({"error": f"未知格式 {fmt}"})


@bp.route("/api/leaderboard")
def api_leaderboard():
    return jsonify(profiles.leaderboard(database.load()))


@bp.route("/leaderboard")
def leaderboard():
    return _page("排行榜", "<pre id='lb'></pre>", "fetch('/api/leaderboard').then(r=>r.json()).then(d=>{document.getElementById('lb').textContent=d.map(x=>x.rank+'. '+x.name+' 局'+x.games+' 胜率'+x.win_rate+'% MVP'+x.mvp).join('\\n')||'（空态：尚无档案）';});")


@bp.route("/api/profiles/<name>")
def api_profiles(name: str):
    page = profiles.profile_page(database.load(), name)
    return jsonify(page) if page else jsonify({"error": "无档案"})


@bp.route("/profiles/<name>")
def profile_page(name: str):
    return _page(f"档案：{name}", "<pre id='pf'></pre>", f"fetch('/api/profiles/{name}').then(r=>r.json()).then(d=>{{document.getElementById('pf').textContent=JSON.stringify(d,null,1);}});")


@bp.route("/api/cost")
def api_cost():
    """N22-07 成本仪表盘：读账本聚合＋阈值告警（A22-02 cost_ledger）。"""
    if S.GAME is None:
        return jsonify(cost.report({}))
    return jsonify(cost.report(S.GAME.get("eval_meta") or {}))


@bp.route("/cost")
def cost_page():
    return _page("成本仪表盘", "<pre id='c' aria-live='polite'></pre>", "function tick(){fetch('/api/cost').then(r=>r.json()).then(d=>{document.getElementById('c').textContent=JSON.stringify(d,null,1);});}setInterval(tick,3000);tick();")


@bp.route("/api/rules")
def api_rules():
    """N22-05 规则速查：data/rules_cards.yaml（R22-01）。"""
    return jsonify({"cards": workshop.rules_cards()})


@bp.route("/rules")
def rules_page():
    return _page("规则速查", "<pre id='r'></pre>", "fetch('/api/rules').then(r=>r.json()).then(d=>{document.getElementById('r').textContent=(d.cards||[]).map(c=>c.id+'｜'+c.title+'：'+(c.summary||c.text||'')).join('\\n')||'（空态：规则卡未落盘）';});")


@bp.route("/api/coach")
def api_coach():
    """N22-09 复盘教练：3–5 条；预算上限；COACH_ON 默认关→跳过。"""
    if not S.COACH_ON:
        return jsonify({"coach": []})
    ask, _ = ports.review_channels()
    result = (S.GAME.get("review") if S.GAME is not None else None) or {}
    if not ask or not result.get("ok"):
        return jsonify({"coach": [], "reason": "评审通道未注入或无复盘结果（跳过）"})
    return jsonify({"coach": coach.coach(ask, result)})


@bp.route("/api/scenarios")
def api_scenarios():
    """N22-12 场景模板库（data/scenarios/*.yaml）。"""
    return jsonify({"scenarios": scenarios.names()})


@bp.route("/api/rate", methods=["POST"])
def api_rate():
    """N22-02 1–5 星众包评分（内存；/api/ratings 聚合）。"""
    body = request.get_json(silent=True) or {}
    stars = body.get("stars")
    if isinstance(stars, int) and not isinstance(stars, bool) and 1 <= stars <= 5:
        S._RATINGS.append(stars)
        return jsonify({"ok": True, "aggregate": judge.aggregate_ratings(S._RATINGS)})
    return jsonify({"ok": False, "reason": "stars 须为 1–5 整数"})


@bp.route("/api/ratings")
def api_ratings():
    return jsonify(judge.aggregate_ratings(S._RATINGS))
