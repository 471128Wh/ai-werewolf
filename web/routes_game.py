# -*- coding: utf-8 -*-
"""对局路由：首页/私密面板/观察面板/日志/提交/时间线/SSE/回放。（自 web/app.py 拆出，URL 与响应不变）。共享一局经 web.state.S 在调用时读取。"""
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
bp = Blueprint("game", __name__)


@bp.route("/")
def index():
    return _page("AI狼人杀 v22.0-snap-007", "<pre id='log' aria-live='polite'></pre><input id='ans' aria-label='你的回答'><button type='button' onclick=\"send()\">发送</button>", "function tick(){fetch('/api/log').then(r=>r.json()).then(d=>{"
                 "document.getElementById('log').textContent=d.log.join('\\n');"
                 "document.getElementById('ans').placeholder=d.pending||'';});}"
                 "function send(){fetch('/api/submit',{method:'POST',headers:{'Content-Type':'application/json'},"
                 "body:JSON.stringify({text:document.getElementById('ans').value)});"
                 "document.getElementById('ans').value='';}"
                 "setInterval(tick,1000);tick();")


@bp.route("/private")
def private_page():
    return _page("我的私密面板（仅你可见）", "<pre id='p'></pre>", "function tick(){fetch('/api/private').then(r=>r.json()).then(d=>{"
                 "document.getElementById('p').textContent='底牌：'+(d.role||'?')+'\\n'+(d.private||'（对局未开始）');});}"
                 "setInterval(tick,1500);tick();")


@bp.route("/observe")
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


@bp.route("/api/log")
def api_log():
    """B-02：日志全窗（无 [-200:] 截断）。"""
    if S.COMM is None:
        return jsonify({"log": [], "pending": None})
    return jsonify({"log": [f"[{e['kind']}] {e['text']}" for e in S.COMM.log], "pending": S.COMM.pending})


@bp.route("/api/submit", methods=["POST"])
def api_submit():
    if S.COMM:
        S.COMM.submit_answer((request.get_json(silent=True) or {}).get("text", ""))
    return jsonify({"ok": True})


@bp.route("/api/private")
def api_private():
    """B-01①：人类自己的私密信息（查验/信念/刀口等）随时可看——只读，不代打。"""
    if S.GAME is None:
        return jsonify({"private": "", "pending": None, "role": None})
    me = by_id(S.GAME, config.HUMAN_SEAT)
    try:
        from agents import prompts
        text = prompts.private_info(S.GAME, me)
    except Exception as e:  # noqa: BLE001 —— 面板读取失败要带回界面
        text = f"（私密面板暂不可用：{e}）"
    return jsonify({"private": text, "pending": S.COMM.pending if S.COMM else None, "role": me.role})


@bp.route("/api/observe")
def api_observe():
    """B-01②：上帝视角——全部 AI 会话原文、决策依据、状态快照、夜聊全文（按座位筛选）。只读。"""
    if S.GAME is None:
        return jsonify({"error": "对局未开始"})
    seat = request.args.get("seat", type=int)
    try:
        snaps = glog.query(S.GAME, actor=seat) if seat else glog.query(S.GAME)
        em = S.GAME.get("eval_meta") or {}
        return jsonify({
            "day": S.GAME["day"],
            "phase": S.GAME["phase"],
            "board": S.GAME.board_id,
            "seats": [{"pid": p.id, "name": (S.GAME.personas.get(p.id) or {}).get("name", "你" if p.human else p.name), "role": p.role, "alive": p.alive, "human": p.human} for p in S.GAME.players],
            "snapshots": snaps,
            "wolf_channel": list(S.GAME["wolf_channel"]),
            "speeches": list(S.GAME["speeches"]),
            "vote_layers": dict(em.get("vote_layers") or {}),
            "invalid_targets": dict(em.get("invalid_targets") or {}),
        })
    except Exception as e:  # noqa: BLE001 —— 对局线程写入中读到半截：带回界面，不崩
        return jsonify({"error": f"读取中：{e}"})


# ── v22 新路由（只读；开关项默认关）──
@bp.route("/api/timeline")
def api_timeline():
    """W22-02：时间线数据（聚合纯函数 engine/timeline.build）。"""
    if S.GAME is None:
        return jsonify({"events": [], "cursor": 0})
    return jsonify({"events": timeline.build(S.GAME), "cursor": commentary.cursor_state(S.GAME)})


@bp.route("/timeline")
def timeline_page():
    return _page("时间线", "<pre id='tl' aria-live='polite'></pre>", "function tick(){fetch('/api/timeline').then(r=>r.json()).then(d=>{"
                 "document.getElementById('tl').textContent=d.events.map(e=>'D'+(e.day||0)+' '+e.phase+' ['+e.kind+'] '+e.text).join('\\n');});}"
                 "setInterval(tick,2000);tick();")


@bp.route("/api/sse")
def api_sse():
    """W22-03 SSE 增量推送：游标＝?cursor= 或 Last-Event-ID；背压 SSE_MAX_EVENTS；SSE_ON 默认 False → JSON 提示不流式。
    解说行（N22-13）仅在 COMMENTARY_ON 时经评审通道生成并防剧透过滤；不代打、不改对局。"""
    if not S.SSE_ON:
        return jsonify({"sse": "disabled", "hint": "SSE_ON=False（默认关）——用 /api/timeline 轮询"})
    cursor = request.args.get("cursor", type=int)
    if cursor is None:
        try:
            cursor = int(request.headers.get("Last-Event-ID", "0"))
        except ValueError:
            cursor = 0

    def gen(cur):
        while True:
            if S.GAME is None:
                yield "event: error\ndata: 对局未开始\n\n"
                break
            events = commentary.public_events(g := S.GAME)  # noqa: F841 —— 线程内读取当前局
            now = commentary.cursor_state(S.GAME)
            for e in commentary.since(events, cur):
                txt = ""
                if commentary.COMMENTARY_ON:
                    ask, _ = ports.review_channels()
                    line = commentary.build_prompt([e], S.GAME["phase"])
                    if ask and line:
                        txt = commentary.filter_line(ask("commentary", [{"role": "user", "content": line}]))
                yield f"id: {now}\nevent: {e.get('t')}\ndata: {json.dumps({'e': e, 'c': txt}, ensure_ascii=False)}\n\n"
            cur = now
            time.sleep(1.0)
    return Response(stream_with_context(gen(cursor)), mimetype="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@bp.route("/api/replay")
def api_replay():
    """W22-04 回放渲染器 v1：快照＋按天渲染；只读。"""
    if S.GAME is None:
        return jsonify({"error": "对局未开始"})
    snap = replay.snapshot(S.GAME)
    day = request.args.get("day", type=int)
    return jsonify({"days": replay.days(snap), "render": replay.render(snap, day), "day": day})


@bp.route("/replay")
def replay_page():
    return _page("回放", "<p>天：<input id='day' size='3' aria-label='回放天数'><button type='button' onclick=\"go()\">渲染</button></p><pre id='rp'></pre>", "function go(){const d=document.getElementById('day').value;fetch('/api/replay'+(d?'?day='+d:'')).then(r=>r.json()).then(x=>{document.getElementById('rp').textContent=x.render||x.error||'';});}go();")
