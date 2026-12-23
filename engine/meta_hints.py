# -*- coding: utf-8 -*-
"""给玩家的跨局提示（自 engine/meta.py 拆出）：老朋友提示 familiar_block(_db)／战术提示 tactic_line(_db)／tell 追加 append_tells／复盘回写 write_review_to_meta。调用方（agents/prompts·decisions、engine/wolf_talk、测试）经 engine.meta 门面取用，签名不变。"""
from __future__ import annotations
import copy
import json
import pathlib
from dataclasses import dataclass
import config
from engine.types import by_id
from engine import database, learning
from engine.meta_store import _load  # noqa: F401
from engine.meta_store import pkey  # noqa: F401
from engine.meta_store import save  # noqa: F401


def familiar_block(g, me) -> str:
    """老朋友档案（默认入口，签名不变）：委托 familiar_block_db（库按需加载）。"""
    return familiar_block_db(g, me)


def familiar_block_db(g, me, db: dict | None = None) -> str:
    """老朋友档案：谁记得我 / 我记得谁 / 战绩 / 打法数据——只作关注先验，不构成怀疑依据。
    v21.0 snap-004（E-03 接线）：尾部追加【复盘反馈】（跨局学习）＋【对手建模】（本局判读聚合）＋【本局复盘提醒】——
    复盘结果经此处进 private_info，改变下一局发言/投票/刀口决策（只读，不写盘）。
    v22.0-snap-007（R22-02／Z-12）：db 显式传参（database 库；None＝按需加载）——热路径调用方可复用已加载的库。"""
    data = _load()
    db = db if db is not None else database.load()
    inner = learning.in_game_note(g, me)
    if data.get("games_total", 0) == 0:
        return "（首局，暂无历史）" + (f"\n【本局复盘提醒】{inner}" if inner else "")
    me_key = pkey(g, me)
    if not me_key:
        return ""
    my = data.get(me_key, {}).get("grudges", [])
    lines = []
    for q in g.players:
        if q.id == me.id:
            continue
        q_key = pkey(g, q)
        if not q_key:
            continue
        prof = data.get(q_key, {})
        if not prof.get("games"):
            continue
        wr = round(100 * prof.get("wins", 0) / prof["games"])
        va = (f"，投狼准确率{round(100 * prof.get('vote_hits', 0) / prof['vote_total'])}%" if prof.get("vote_total") else "")
        roles = "、".join(prof.get("roles", [])[-3:])
        line = f"{q.id}号·{q_key}：同局{prof['games']}次，胜率{wr}%{va}，近三局[{roles or '无'}]"
        his = [x for x in prof.get("grudges", []) if x.get("target") == me_key]
        mine = [x for x in my if x.get("target") == q_key]
        if his:
            line += f"；他记得你（{his[-1]['reason']}）"
        if mine:
            line += f"；你记得他（{mine[-1]['reason']}）"
        tells = prof.get("tells", [])[-2:]
        if tells:
            line += f"；印象：{'；'.join(tells)}"
        tacs = prof.get("tactics", {})
        if tacs:
            tp = "、".join(f"{k}{v['ok']}/{v['n']}" for k, v in list(tacs.items())[:2] if v.get("n"))
            if tp:
                line += f"；打法[{tp}]"
        cp = prof.get("call_power", {})
        if cp.get("calls") and cp.get("voters"):
            line += f"，归票号召力{round(100 * cp['followed'] / cp['voters'])}%"
        lines.append(line)
    tails = []
    note = learning.cross_game_note(db, me_key)
    if note:
        tails.append("【复盘反馈（跨局学习，只作改进提醒）】" + note)
    om = learning.opponent_model(g, me)
    if om:
        tails.append("【对手建模（本局判读聚合，只是先验）】" + om)
    if inner:
        tails.append("【本局复盘提醒】" + inner)
    body = "\n".join(lines) if lines else "（老朋友暂无对局档案）"
    return "\n".join([body] + tails)


def tactic_line(g, w) -> str:
    """过往战术统计（默认入口，签名不变）：委托 tactic_line_db。"""
    return tactic_line_db(g, w)


def tactic_line_db(g, w, data: dict | None = None) -> str:
    """过往战术统计（供夜间分工讨论注入——跨局策略进化）。
    v22.0-snap-007（R22-02／Z-12）：data 显式传参（跨局档案；None＝按需加载）。"""
    data = data if data is not None else _load()
    prof = data.get(pkey(g, w), {}) or {}
    t = prof.get("tactics", {})
    parts = [f"{k}{v['ok']}/{v['n']}" for k, v in t.items() if v.get("n")]
    return ("你的跨局打法数据（成功=用该打法撑过前3天）：" + "、".join(parts[:3])) if parts else ""


def append_tells(name_notes: dict) -> None:
    """终局印象入档（白名单：只接受本库人设名——防幻觉名字孤儿档案）。"""
    valid = {per["name"] for per in config.PERSONAS["personas"]}
    data = _load()
    for name, note in name_notes.items():
        if name not in valid or not note:
            continue
        prof = data.setdefault(name, {})
        prof["tells"] = (prof.get("tells", []) + [str(note)[:30]])[-6:]
    save(data)


def write_review_to_meta(a, result) -> None:
    """九维滚动均值 + MVP/SVP/LVP 次数 + 评审准确率，写入跨局档案（A-06：作为 ports.review_sink 注入）。"""
    if not result.get("ok"):
        return
    data = _load()
    pid2key = {p["pid"]: p.get("persona") for p in a.players}
    for pid, key in pid2key.items():
        if not key:
            continue
        prof = data.setdefault(key, {})
        dims = result.get("peer_dims", {}).get(pid)
        if dims:
            n = prof.get("review_n", 0)
            old = prof.get("dims", {})
            prof["dims"] = {d: round((old.get(d, 0) * n + float(v)) / (n + 1), 1) for d, v in dims.items()}
            prof["review_n"] = n + 1
        for k in ("mvp", "svp", "lvp"):
            if result.get(k) == pid:
                prof[k] = prof.get(k, 0) + 1
        acc = result.get("voter_accuracy", {}).get(pid)
        if acc is not None:
            n = prof.get("review_vote_n", 0)
            prof["review_acc"] = round((prof.get("review_acc", 0.0) * n + acc) / (n + 1), 2)
            prof["review_vote_n"] = n + 1
    save(data)
