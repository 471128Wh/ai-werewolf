# -*- coding: utf-8 -*-
"""工坊路由：板子与人设校验。（自 web/app.py 拆出，URL 与响应不变）。共享一局经 web.state.S 在调用时读取。"""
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
bp = Blueprint("workshop", __name__)


@bp.route("/workshop")
def workshop_page():
    return _page("工坊（板子／人设校验）", "<p>板子 JSON：<textarea id='b' aria-label='板子 JSON'></textarea><button type='button' onclick=\"vb()\">校验板子</button></p>"
                 "<p>人设 JSON：<textarea id='p' aria-label='人设 JSON'></textarea><button type='button' onclick=\"vp()\">校验人设</button></p><pre id='out' aria-live='polite'></pre>", "function post(u,id){fetch(u,{method:'POST',headers:{'Content-Type':'application/json'},body:document.getElementById(id).value}).then(r=>r.json()).then(d=>{document.getElementById('out').textContent=JSON.stringify(d,null,1);});}"
                 "function vb(){post('/api/workshop/board','b');}function vp(){post('/api/workshop/persona','p');}")


@bp.route("/api/workshop/board", methods=["POST"])
def api_workshop_board():
    return jsonify({"errors": workshop.validate_board(request.get_json(silent=True) or {})})


@bp.route("/api/workshop/persona", methods=["POST"])
def api_workshop_persona():
    return jsonify({"errors": workshop.validate_persona(request.get_json(silent=True) or {})})
