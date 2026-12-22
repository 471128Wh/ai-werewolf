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
app = Flask(__name__)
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


def _page(title: str, body: str, script: str) -> str:
    nav = ("<nav aria-label='主导航'><p><a href='/'>对局</a>｜<a href='/private'>我的私密面板</a>｜<a href='/observe'>观察面板（上帝视角）</a>"
           "｜<a href='/timeline'>时间线</a>｜<a href='/replay'>回放</a>｜<a href='/leaderboard'>排行榜</a>｜<a href='/cost'>成本</a>｜<a href='/rules'>规则速查</a>｜<a href='/workshop'>工坊</a></p></nav>")
    return (f"<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width, initial-scale=1'>"
            f"<title>{title}</title></head><body><main><h1>{title}</h1>{nav}{body}</main><script>{script}</script></body></html>")


@app.route("/")
def index():
    return _page("AI狼人杀 v22.0-snap-007", "<pre id='log' aria-live='polite'></pre><input id='ans' aria-label='你的回答'><button type='button' onclick=\"send()\">发送</button>", "function tick(){fetch('/api/log').then(r=>r.json()).then(d=>{"
                 "document.getElementById('log').textContent=d.log.join('\\n');"
                 "document.getElementById('ans').placeholder=d.pending||'';});}"
                 "function send(){fetch('/api/submit',{method:'POST',headers:{'Content-Type':'application/json'},"
                 "body:JSON.stringify({text:document.getElementById('ans').value)});"
                 "document.getElementById('ans').value='';}"
                 "setInterval(tick,1000);tick();")


@app.route("/private")
def private_page():
    return _page("我的私密面板（仅你可见）", "<pre id='p'></pre>", "function tick(){fetch('/api/private').then(r=>r.json()).then(d=>{"
                 "document.getElementById('p').textContent='底牌：'+(d.role||'?')+'\\n'+(d.private||'（对局未开始）');});}"
                 "setInterval(tick,1500);tick();")


@app.route("/observe")
def observe_page():
    body = ("<p>座位：<input id='seat' size='3' aria-label='座位筛选'><button type='button' onclick=\"setSeat()\">筛选</button>（空＝全部）</p>"
            "<h3>座位</h3><pre id='seats'></pre><h3>决策快照（原文/依据/行动/状态）</h3><pre id='snaps'></pre>"
            "<h3>狼队夜聊全文</h3><pre id='wolf'></pre><h3>发言全文</h3><pre id='sp'></pre>")
    return _page("观察面板（上帝视角·只读·默认全开）", body, "let SEAT='';function setSeat(){SEAT=document.getElementById('seat').value;tick();}"
                 "function tick(){fetch('/api/observe'+(SEAT?'?seat='+SEAT:'')).then(r=>r.json()).then(d=>{"
                 "if(d.error){document.getElementById('seats').textContent=d.error;return;}"
                 "document.getElementById('seats').textContent='第'+d.day+'天 '+d.phase+'\\n'+"
                 "d.seats.map(s=>s.pid+'号·'+s.name+'（'+s.role+'）'+(s.alive?'':'†')+(s.human?' [人类]':'')).join('\\n');"
                 "document.getElementById('snaps').textContent=(d.snapshots||[]).map(s=>'#'+s.t+' D'+s.day+' '+s.kind+' '+s.actor+'号 | 依据: '+s.basis+' | 行动: '+s.parsed+'\\n 原文: '+s.raw+'\\n 状态: '+JSON.stringify(s.state)).join('\\n');"
                 "document.getElementById('wolf').textContent=(d.wolf_channel||[]).map(e=>'D'+e.day+' 第'+(e.round||0)+'轮 '+(e.pid?(e.pid+'号'):'【协商】')+'：'+e.text).join('\\n');"
                 "document.getElementById('sp').textContent=(d.speeches||[]).map(s=>'D'+s.day+' '+s.pid+'号['+(s.tag||'')+'] '+s.text).join('\\n');});}"
                 "setInterval(tick,1500);tick();")


@app.route("/api/log")
def api_log():
    """B-02：日志全窗（无 [-200:] 截断）。"""
    if COMM is None:
        return jsonify({"log": [], "pending": None})
    return jsonify({"log": [f"[{e['kind']}] {e['text']}" for e in COMM.log], "pending": COMM.pending})


@app.route("/api/submit", methods=["POST"])
def api_submit():
    if COMM:
        COMM.submit_answer((request.get_json(silent=True) or {}).get("text", ""))
    return jsonify({"ok": True})


@app.route("/api/private")
def api_private():
    """B-01①：人类自己的私密信息（查验/信念/刀口等）随时可看——只读，不代打。"""
    if GAME is None:
        return jsonify({"private": "", "pending": None, "role": None})
    me = by_id(GAME, config.HUMAN_SEAT)
    try:
        from agents import prompts
        text = prompts.private_info(GAME, me)
    except Exception as e:  # noqa: BLE001 —— 面板读取失败要带回界面
        text = f"（私密面板暂不可用：{e}）"
    return jsonify({"private": text, "pending": COMM.pending if COMM else None, "role": me.role})


@app.route("/api/observe")
def api_observe():
    """B-01②：上帝视角——全部 AI 会话原文、决策依据、状态快照、夜聊全文（按座位筛选）。只读。"""
    if GAME is None:
        return jsonify({"error": "对局未开始"})
    seat = request.args.get("seat", type=int)
    try:
        snaps = glog.query(GAME, actor=seat) if seat else glog.query(GAME)
        em = GAME.get("eval_meta") or {}
        return jsonify({
            "day": GAME["day"],
            "phase": GAME["phase"],
            "board": GAME.board_id,
            "seats": [{"pid": p.id, "name": (GAME.personas.get(p.id) or {}).get("name", "你" if p.human else p.name), "role": p.role, "alive": p.alive, "human": p.human} for p in GAME.players],
            "snapshots": snaps,
            "wolf_channel": list(GAME["wolf_channel"]),
            "speeches": list(GAME["speeches"]),
            "vote_layers": dict(em.get("vote_layers") or {}),
            "invalid_targets": dict(em.get("invalid_targets") or {}),
        })
    except Exception as e:  # noqa: BLE001 —— 对局线程写入中读到半截：带回界面，不崩
        return jsonify({"error": f"读取中：{e}"})


# ── v22 新路由（只读；开关项默认关）──
@app.route("/api/timeline")
def api_timeline():
    """W22-02：时间线数据（聚合纯函数 engine/timeline.build）。"""
    if GAME is None:
        return jsonify({"events": [], "cursor": 0})
    return jsonify({"events": timeline.build(GAME), "cursor": commentary.cursor_state(GAME)})


@app.route("/timeline")
def timeline_page():
    return _page("时间线", "<pre id='tl' aria-live='polite'></pre>", "function tick(){fetch('/api/timeline').then(r=>r.json()).then(d=>{"
                 "document.getElementById('tl').textContent=d.events.map(e=>'D'+(e.day||0)+' '+e.phase+' ['+e.kind+'] '+e.text).join('\\n');});}"
                 "setInterval(tick,2000);tick();")


@app.route("/api/sse")
def api_sse():
    """W22-03 SSE 增量推送：游标＝?cursor= 或 Last-Event-ID；背压 SSE_MAX_EVENTS；SSE_ON 默认 False → JSON 提示不流式。
    解说行（N22-13）仅在 COMMENTARY_ON 时经评审通道生成并防剧透过滤；不代打、不改对局。"""
    if not SSE_ON:
        return jsonify({"sse": "disabled", "hint": "SSE_ON=False（默认关）——用 /api/timeline 轮询"})
    cursor = request.args.get("cursor", type=int)
    if cursor is None:
        try:
            cursor = int(request.headers.get("Last-Event-ID", "0"))
        except ValueError:
            cursor = 0

    def gen(cur):
        while True:
            if GAME is None:
                yield "event: error\ndata: 对局未开始\n\n"
                break
            events = commentary.public_events(g := GAME)  # noqa: F841 —— 线程内读取当前局
            now = commentary.cursor_state(GAME)
            for e in commentary.since(events, cur):
                txt = ""
                if commentary.COMMENTARY_ON:
                    ask, _ = ports.review_channels()
                    line = commentary.build_prompt([e], GAME["phase"])
                    if ask and line:
                        txt = commentary.filter_line(ask("commentary", [{"role": "user", "content": line}]))
                yield f"id: {now}\nevent: {e.get('t')}\ndata: {json.dumps({'e': e, 'c': txt}, ensure_ascii=False)}\n\n"
            cur = now
            time.sleep(1.0)
    return Response(stream_with_context(gen(cursor)), mimetype="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.route("/api/replay")
def api_replay():
    """W22-04 回放渲染器 v1：快照＋按天渲染；只读。"""
    if GAME is None:
        return jsonify({"error": "对局未开始"})
    snap = replay.snapshot(GAME)
    day = request.args.get("day", type=int)
    return jsonify({"days": replay.days(snap), "render": replay.render(snap, day), "day": day})


@app.route("/replay")
def replay_page():
    return _page("回放", "<p>天：<input id='day' size='3' aria-label='回放天数'><button type='button' onclick=\"go()\">渲染</button></p><pre id='rp'></pre>", "function go(){const d=document.getElementById('day').value;fetch('/api/replay'+(d?'?day='+d:'')).then(r=>r.json()).then(x=>{document.getElementById('rp').textContent=x.render||x.error||'';});}go();")


@app.route("/api/private_viz")
def api_private_viz():
    """W22-05 私密面板可视化：演化日志／多样性指数＋SVG／读法表（含对人类的读法）。只读。"""
    if GAME is None:
        return jsonify({"error": "对局未开始"})
    return jsonify(profiles.private_viz(GAME, by_id(GAME, config.HUMAN_SEAT)))


@app.route("/api/compare")
def api_compare():
    """W22-06／N22-14：反事实分支——副本上推进（只读不写回、N 步上限）；CF_ON 默认 False。"""
    if not CF_ON or GAME is None:
        return jsonify({"compare": "disabled" if not CF_ON else "对局未开始"})
    seat = request.args.get("seat", default=config.HUMAN_SEAT, type=int)
    ov = request.args.get("override", "")
    base = {"decisions": glog.query(GAME, actor=seat), "winner": GAME.winner, "days": GAME["day"]}
    alt = counterfactual.branch(GAME, seat, ov)
    return jsonify({"baseline": base, "branch": alt, "view": timeline.compare_decisions(base["decisions"], alt.get("decisions", []))})


@app.route("/api/export/<fmt>")
def api_export(fmt: str):
    """N22-03：三导出（json／html／markdown）＋脱敏；只读。"""
    if GAME is None:
        return jsonify({"error": "对局未开始"})
    if fmt == "json":
        return Response(exporter.to_json(GAME), mimetype="application/json")
    if fmt == "html":
        return Response(exporter.to_html(GAME), mimetype="text/html")
    if fmt == "md":
        return Response(exporter.to_markdown(GAME), mimetype="text/markdown")
    return jsonify({"error": f"未知格式 {fmt}"})


@app.route("/api/leaderboard")
def api_leaderboard():
    return jsonify(profiles.leaderboard(database.load()))


@app.route("/leaderboard")
def leaderboard():
    return _page("排行榜", "<pre id='lb'></pre>", "fetch('/api/leaderboard').then(r=>r.json()).then(d=>{document.getElementById('lb').textContent=d.map(x=>x.rank+'. '+x.name+' 局'+x.games+' 胜率'+x.win_rate+'% MVP'+x.mvp).join('\\n')||'（空态：尚无档案）';});")


@app.route("/api/profiles/<name>")
def api_profiles(name: str):
    page = profiles.profile_page(database.load(), name)
    return jsonify(page) if page else jsonify({"error": "无档案"})


@app.route("/profiles/<name>")
def profile_page(name: str):
    return _page(f"档案：{name}", "<pre id='pf'></pre>", f"fetch('/api/profiles/{name}').then(r=>r.json()).then(d=>{{document.getElementById('pf').textContent=JSON.stringify(d,null,1);}});")


@app.route("/api/cost")
def api_cost():
    """N22-07 成本仪表盘：读账本聚合＋阈值告警（A22-02 cost_ledger）。"""
    if GAME is None:
        return jsonify(cost.report({}))
    return jsonify(cost.report(GAME.get("eval_meta") or {}))


@app.route("/cost")
def cost_page():
    return _page("成本仪表盘", "<pre id='c' aria-live='polite'></pre>", "function tick(){fetch('/api/cost').then(r=>r.json()).then(d=>{document.getElementById('c').textContent=JSON.stringify(d,null,1);});}setInterval(tick,3000);tick();")


@app.route("/api/rules")
def api_rules():
    """N22-05 规则速查：data/rules_cards.yaml（R22-01）。"""
    return jsonify({"cards": workshop.rules_cards()})


@app.route("/rules")
def rules_page():
    return _page("规则速查", "<pre id='r'></pre>", "fetch('/api/rules').then(r=>r.json()).then(d=>{document.getElementById('r').textContent=(d.cards||[]).map(c=>c.id+'｜'+c.title+'：'+(c.summary||c.text||'')).join('\\n')||'（空态：规则卡未落盘）';});")


@app.route("/api/coach")
def api_coach():
    """N22-09 复盘教练：3–5 条；预算上限；COACH_ON 默认关→跳过。"""
    if not COACH_ON:
        return jsonify({"coach": "disabled"})
    ask, _ = ports.review_channels()
    result = (GAME.get("review") if GAME is not None else None) or {}
    if not ask or not result.get("ok"):
        return jsonify({"coach": [], "reason": "评审通道未注入或无复盘结果（跳过）"})
    return jsonify({"coach": coach.coach(ask, result)})


@app.route("/api/scenarios")
def api_scenarios():
    """N22-12 场景模板库（data/scenarios/*.yaml）。"""
    return jsonify({"scenarios": scenarios.names()})


@app.route("/api/rate", methods=["POST"])
def api_rate():
    """N22-02 1–5 星众包评分（内存；/api/ratings 聚合）。"""
    body = request.get_json(silent=True) or {}
    stars = body.get("stars")
    if isinstance(stars, int) and not isinstance(stars, bool) and 1 <= stars <= 5:
        _RATINGS.append(stars)
        return jsonify({"ok": True, "aggregate": judge.aggregate_ratings(_RATINGS)})
    return jsonify({"ok": False, "reason": "stars 须为 1–5 整数"})


@app.route("/api/ratings")
def api_ratings():
    return jsonify(judge.aggregate_ratings(_RATINGS))


@app.route("/workshop")
def workshop_page():
    return _page("工坊（板子／人设校验）", "<p>板子 JSON：<textarea id='b' aria-label='板子 JSON'></textarea><button type='button' onclick=\"vb()\">校验板子</button></p>"
                 "<p>人设 JSON：<textarea id='p' aria-label='人设 JSON'></textarea><button type='button' onclick=\"vp()\">校验人设</button></p><pre id='out' aria-live='polite'></pre>", "function post(u,id){fetch(u,{method:'POST',headers:{'Content-Type':'application/json'},body:document.getElementById(id).value}).then(r=>r.json()).then(d=>{document.getElementById('out').textContent=JSON.stringify(d,null,1);});}"
                 "function vb(){post('/api/workshop/board','b');}function vp(){post('/api/workshop/persona','p');}")


@app.route("/api/workshop/board", methods=["POST"])
def api_workshop_board():
    return jsonify({"errors": workshop.validate_board(request.get_json(silent=True) or {})})


@app.route("/api/workshop/persona", methods=["POST"])
def api_workshop_persona():
    return jsonify({"errors": workshop.validate_persona(request.get_json(silent=True) or {})})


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
