# -*- coding: utf-8 -*-
"""Web 界面（v21.0 snap-004：B-01 私密面板＋上帝视角观察页／B-02 全文窗／线程兜底／X-09 decider 注入）。
用法：python web/app.py → http://127.0.0.1:5000（玩）；/private（我的私密面板）；/observe（观察面板，默认全开、只读）。
R-21-7 边界四条（tests/test_observe.py 静态 grep）：AI 看不到人类私密信息（P-06 门控不变）；
AI 不知被观察——本文件不被 engine/agents import，提示词与行为不因观察改变；观察数据只读、不进任何提示词；
人类 11 号玩家权利不变，观察不代打。"思考过程"口径：观察页展示 LLM 原始回复全文（glog 快照 raw）＋解析后行动（parsed）＋依据（basis）＋状态快照（state）。
数据源：glog.query（决策快照）／g["wolf_channel"]（夜聊全文，含轮次）／g["speeches"]／prompts.private_info（仅人类自己）。
v1.2：D-04 终局 absorb 接线；人类座位跟随 config.HUMAN_SEAT（F-05=11）。
v21.0 snap-004 入口接线：ports.install(decisions)（X-09）；ports.install_review(..., sink=meta.write_review_to_meta)（A-06）；
局终 database.record_game＋learning.absorb_game_errors（E-02/E-03）。
v22.0-snap-007（阶段 12）：
- W22-01 a11y：html lang／main／nav aria-label／aria-live 日志／label 输入／button type；ROUTE_TABLE 路由表；A11Y_CHECKLIST
- W22-02 时间线：/api/timeline＋/timeline（engine/timeline 聚合纯函数）
- W22-03 SSE：/api/sse（游标＝?cursor= 或 Last-Event-ID；背压 SSE_MAX_EVENTS；SSE_ON 默认 False＝JSON 提示不流式）
- W22-04 回放：/api/replay＋/replay（engine/replay 快照＋渲染）
- W22-05 私密面板可视化：/api/private_viz（演化日志／多样性指数＋SVG／读法表含对人类的读法）
- W22-06 决策对比：/api/compare（N22-14 反事实分支：副本上推进，只读不写回，N 步上限；CF_ON 默认 False）
- N22-03 导出 /api/export/{json,html,md}（脱敏）；N22-04 /leaderboard／/profiles/<name>；N22-05 /rules；
  N22-07 /cost；N22-09 /api/coach（COACH_ON 默认关）；N22-12 /api/scenarios；N22-13 解说经评审通道（COMMENTARY_ON 默认关）；
  N22-15 /debug 仅 DEBUG_ON=True 时注册（默认无该路由）；N22-16 /workshop；N22-02 /api/rate 众包评分
- 既有五路由（/、/private、/observe、/api/log、/api/submit、/api/private、/api/observe）契约不变
v22（Z-64）：/replay 页 JS 三元拼写修正。"""
from __future__ import annotations
import json
import pathlib
import sys
import threading
import time
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from flask import Flask, Response, jsonify, request, stream_with_context  # noqa: E402
from engine import state, meta, recall, ports, database, learning, glog  # noqa: E402
from engine import timeline, replay, export as exporter, profiles, coach, counterfactual, debug as debugkit  # noqa: E402
from engine import workshop, scenarios, cost, commentary, judge, logic  # noqa: E402
from engine.types import by_id  # noqa: E402
import comm  # noqa: E402
import config  # noqa: E402
from web import routes_game, routes_eval, routes_workshop  # noqa: E402 结构分层：三张蓝图
app = Flask(__name__)
app.register_blueprint(routes_game.bp)
app.register_blueprint(routes_eval.bp)
app.register_blueprint(routes_workshop.bp)
COMM = None
THREAD = None
GAME = None
_REVIEW_META: dict = {}
SSE_ON = False  # W22-03 开关：默认关＝/api/sse 不流式
CF_ON = False  # N22-14 开关：默认关＝/api/compare 只读提示
COACH_ON = False  # N22-09 开关：默认关
DEBUG_ON = False  # N22-15 开关：默认关＝无 /debug 路由
_RATINGS: list = []  # N22-02 众包评分（内存）
ROUTE_TABLE: dict = {
    "/": "对局页（玩）",
    "/private": "私密面板（仅自己）",
    "/observe": "观察面板（上帝视角只读）",
    "/timeline": "时间线",
    "/replay": "回放",
    "/leaderboard": "排行榜",
    "/cost": "成本仪表盘",
    "/rules": "规则速查",
    "/workshop": "工坊（板子/人设校验）",
    "/api/log": "日志全窗",
    "/api/submit": "人类回答",
    "/api/private": "私密信息",
    "/api/observe": "观察数据",
    "/api/timeline": "时间线数据",
    "/api/sse": "SSE 增量推送（开关）",
    "/api/replay": "回放数据",
    "/api/private_viz": "私密面板可视化",
    "/api/compare": "决策对比（开关）",
    "/api/export/<fmt>": "导出",
    "/api/leaderboard": "排行榜数据",
    "/api/profiles/<name>": "档案数据",
    "/api/cost": "成本数据",
    "/api/rules": "规则卡",
    "/api/coach": "复盘教练（开关）",
    "/api/scenarios": "场景模板",
    "/api/rate": "众包评分",
    "/api/ratings": "评分聚合",
    "/api/workshop/board": "板子校验",
    "/api/workshop/persona": "人设校验",
    "/debug": "调试台（仅 DEBUG_ON）",
    "/api/debug/step": "单步推进（仅 DEBUG_ON）",
    "/api/debug/override": "覆盖（仅 DEBUG_ON）",
    "/api/debug/fork": "分叉（仅 DEBUG_ON）",
}
A11Y_CHECKLIST: tuple = ("html lang='zh-CN'", "<main> 语义主体", "nav aria-label", "日志 aria-live='polite'", "输入 aria-label", "按钮 type='button'", "对比度：深字浅底", "无仅颜色传达状态")


def _install_all():
    """X-09：生产入口注入 decider；A-06：评审通道含 sink（回写跨局档案）。"""
    from agents import llm, reviewer, decisions
    ports.install(decisions)
    ports.install_review(lambda kind, messages: llm.ask_messages(messages, meta=_REVIEW_META), reviewer.ask_ballot, sink=meta.write_review_to_meta)


def _run():
    """对局线程：异常兜底写日志（不让 web 线程静默死掉）。"""
    try:
        _install_all()
        state.run_game(GAME, COMM)
        recall.absorb(GAME)  # D-04：终局吸收声明/矛盾计数
        meta.record_game(GAME)  # 局终沉淀恩怨（B-02 幂等）
        db = database.record_game(GAME)  # E-02：结构化入库
        learning.absorb_game_errors(db, GAME)  # E-03：失误库
        COMM.ui_log(f"对局结束：{GAME.winner or '烂局'} 获胜", "sys")
        if config.API_KEY and config.REVIEW.get("enabled", True):
            from engine import review, scoring
            result = review.review_game(scoring.build_archive(GAME))
            db = database.record_game(GAME, result)  # 含 hard_dims → 画像九维均值
            database.save(db)
            personas = {p.id: (GAME.personas.get(p.id) or {}).get("name", p.name) for p in GAME.players}
            COMM.ui_log(review.render_report(result, personas), "sys")
    except Exception as e:  # noqa: BLE001 —— web 线程必须把错误带回界面
        if COMM:
            COMM.ui_log(f"对局异常终止：{e}", "sys")
from web.pages import _page  # noqa: F401 门面转出（契约测试 W._page）


if DEBUG_ON:  # N22-15：默认 False＝生产入口无 /debug 路由（守卫测试核 url_map）
    @app.route("/debug")
    def debug_page():
        return _page("调试台", "<p>单步：<button type='button' onclick=\"st()\">推进</button>；覆盖：<input id='k' aria-label='键'><input id='v' aria-label='值'>"
                     "<button type='button' onclick=\"ov()\">覆盖</button>；分叉：<button type='button' onclick=\"fk()\">fork</button></p><pre id='d' aria-live='polite'></pre>", "function st(){fetch('/api/debug/step').then(r=>r.json()).then(d=>{document.getElementById('d').textContent=JSON.stringify(d,null,1);});}"
                     "function ov(){const k=document.getElementById('k').value,v=document.getElementById('v').value;fetch('/api/debug/override?k='+k+'&v='+v).then(r=>r.json()).then(d=>{document.getElementById('d').textContent=JSON.stringify(d,null,1);});}"
                     "function fk(){fetch('/api/debug/fork').then(r=>r.json()).then(d=>{document.getElementById('d').textContent=JSON.stringify(d,null,1);});}")

    @app.route("/api/debug/step")
    def api_debug_step():
        if GAME is None:
            return jsonify({"error": "对局未开始"})
        return jsonify({"result": debugkit.step(GAME), "winner": GAME.winner, "day": GAME["day"]})

    @app.route("/api/debug/override")
    def api_debug_override():
        if GAME is None:
            return jsonify({"error": "对局未开始"})
        ok = debugkit.apply_override(GAME, request.args.get("k", ""), request.args.get("v", ""))
        return jsonify({"ok": ok})

    @app.route("/api/debug/fork")
    def api_debug_fork():
        if GAME is None:
            return jsonify({"error": "对局未开始"})
        g2 = debugkit.fork(GAME)
        return jsonify({"forked": True, "day": g2["day"], "deaths": [dict(d) for d in g2.deaths]})


def main():
    global COMM, THREAD, GAME
    GAME = state.new_game(human_seat=config.HUMAN_SEAT)  # F-05：默认 11 号
    COMM = comm.Comm()
    THREAD = threading.Thread(target=_run, daemon=True)
    THREAD.start()
    app.run(host="127.0.0.1", port=5000, debug=False)


if __name__ == "__main__":
    main()

