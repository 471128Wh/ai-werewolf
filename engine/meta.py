# -*- coding: utf-8 -*-
"""跨局记忆：恩怨/画像/打法/衰减/终局印象/复盘沉淀。
恩怨语义（唯一标准）：被放逐者记恨投票者；偏置出现在被放逐者的 beliefs 里。
v1.2：B-02 record_game 幂等恢复（v18 的 meta_recorded 防重入在 v19 重写中丢失）——
同局指纹已入账则跳过；指纹存最近 20 个，防存档重放重复入账；
C-05 人类投票者不入恩怨（人类无档案，pkey=None 曾产生 target=None 的错配偏置）。
v21.0 snap-004：顺手修 10——record_game 写 appearances（轮换已改 seating 相位，不再消费；保留为观察数据）；
E-03 接线——familiar_block 尾部追加复盘反馈／对手建模／本局提醒（学习闭环进 private_info）。
v22.0-snap-007（R22-02／Z-12）：
- familiar_block_db(g, me, db=None)／tactic_line_db(g, w, data=None)：显式传库——热路径调用方可传入已加载的库，避免盘 I/O；
  familiar_block／tactic_line 既有签名不变，为其默认入口（交叠清单：prompts/night 调用点不变，第16包可切）。
- HOT_CACHE 开关默认 False（旧路径每次读盘）；True 时 _load/save 走 mtime 缓存（缓存返回深拷贝，防未 save 的修改污染）。
- Result／UnitOfWork：最小可逆的 Result 类型＋写盘一次的工作单元（database 第19包消费）。
Z-45（C-08 单次 record_game）重验通过：B-02 幂等（指纹＋meta_recorded）在位；≥3 用例在第24包。"""
from __future__ import annotations
import copy
import json
import pathlib
from dataclasses import dataclass
import config
from engine.types import by_id
from engine import database, learning
from engine.meta_store import DATA, HOT_CACHE, _CACHE, Result, UnitOfWork, _mtime, _load, save, pkey  # noqa: F401 门面转出
from engine.meta_hints import familiar_block, familiar_block_db, tactic_line, tactic_line_db, append_tells, write_review_to_meta  # noqa: F401 门面转出
DATA = pathlib.Path(__file__).resolve().parents[1] / "data" / "meta.json"
TACTICS = ("悍跳", "深水", "冲锋", "倒钩", "煽动", "巡场")


def _mw():
    return config.PERSONAS.get("meta_weight", {})


def _game_fp(g) -> str:
    """局指纹（B-02）：同板同天同死亡序列视为同一局——防重复入账与存档重放。"""
    deaths = ",".join(f"{d['pid']}:{d['cause']}" for d in g.deaths)
    return f"{g.board_id}|{g.winner}|{g['day']}|{deaths}"


def _add_grudge(prof, key, reason, gn):
    prof.setdefault("grudges", []).append({"target": key, "game": gn, "reason": reason})


def _record_grudges(prof, g, gn, holder_pid):
    """只统计放逐票：把我投出局的人，我才记仇。竞选项/警长票不进恩怨（防污染）。
    P0-3：只处理 holder_pid 自己的放逐（多放逐局不串档）。
    C-05：人类投票者 pkey=None → 不记（无档案，防 target=None 错配）。"""
    for d in g.deaths:
        if d.get("cause") != "放逐" or d["pid"] != holder_pid:
            continue
        for v in g.votes:
            if v.get("kind") == "放逐" and v.get("day") == d.get("day"):
                for vid, tgt in (v.get("ballots") or {}).items():
                    if tgt == d["pid"] and vid != d["pid"]:
                        vk = pkey(g, by_id(g, vid))
                        if vk:
                            _add_grudge(prof, vk, f"第{gn}局投票放逐我", gn)


def _tactic_of(g, pid):
    log = [e for e in g.get("wolf_tactic_log", []) if e.get("pid") == pid]
    return log[-1].get("tactic") if log else None


def _dominant_tactic(g, pid):
    cnt = {}
    for e in g.get("wolf_tactic_log", []):
        if e.get("pid") == pid and e.get("tactic") in TACTICS:
            cnt[e["tactic"]] = cnt.get(e["tactic"], 0) + 1
    return max(cnt, key=cnt.get) if cnt else _tactic_of(g, pid)


def record_game(g) -> None:
    """局终沉淀：没打完的局不进档。战绩/胜率/角色史/投票命中/打法画像/归票号召力。
    B-02 幂等：同局指纹已入账则跳过（eval/postgame/web 多路径调用安全）。
    顺手修 10：appearances 按人设名记最近上场局号（观察数据；轮换由 config.seating 相位决定）。"""
    if g.winner is None:
        return
    fp = _game_fp(g)
    if g.get("meta_recorded") == fp:
        return
    data = _load()
    recent = data.get("recent_fps", [])
    if fp in recent:
        g["meta_recorded"] = fp
        return
    data["games_total"] = data.get("games_total", 0) + 1
    gn = data["games_total"]
    for d in g.deaths:
        if d.get("cause") == "放逐":
            dead = by_id(g, d["pid"])
            k = pkey(g, dead)
            if k:
                _record_grudges(data.setdefault(k, {}), g, gn, d["pid"])
    for p in g.players:
        k = pkey(g, p)
        if not k:
            continue
        prof = data.setdefault(k, {})
        data.setdefault("appearances", {})[k] = gn  # 顺手修 10
        prof["games"] = prof.get("games", 0) + 1
        won = (g.winner == "狼人") == (p.role in config.WOLF_ROLE_NAMES)
        prof["wins"] = prof.get("wins", 0) + (1 if won else 0)
        prof["roles"] = (prof.get("roles", []) + [p.role])[-10:]
        for v in g.votes:
            if v.get("kind") != "放逐":
                continue
            t = v["ballots"].get(p.id)
            if t:
                prof["vote_total"] = prof.get("vote_total", 0) + 1
                prof["vote_hits"] = prof.get("vote_hits", 0) + (
                    1 if by_id(g, t).role in config.WOLF_ROLE_NAMES else 0)
        # 打法画像（按夜累积取主导）
        tac = _dominant_tactic(g, p.id)
        if tac:
            slot = prof.setdefault("tactics", {}).setdefault(tac, {"n": 0, "ok": 0})
            slot["n"] += 1
            death_day = next((d["day"] for d in g.deaths if d["pid"] == p.id), 99)
            slot["ok"] += (death_day >= 3)  # 成功=用该打法撑过前 3 天
        # 归票号召力（警长归票跟票率）
        cp = prof.setdefault("call_power", {"calls": 0, "voters": 0, "followed": 0})
        for v in g.votes:
            if v.get("kind") != "放逐" or not v.get("call") or v.get("caller") is None:
                continue
            if v["caller"] == p.id:
                cp["calls"] += 1
                for vid, t in v["ballots"].items():
                    if vid != p.id:
                        cp["voters"] += 1
                        cp["followed"] += (t == v["call"])
    recent.append(fp)
    data["recent_fps"] = recent[-20:]
    save(data)
    g["meta_recorded"] = fp


def apply_meta_to_beliefs(g) -> None:
    """开局把旧怨注入信念：只加关注先验（+bias 封顶 cap），方向 = 持有者 → 仇人。
    竞技护栏（v16.1）：封顶 6——单凭旧怨永远到不了重点怀疑，真怀疑靠本局证据。"""
    data = _load()
    gn = data.get("games_total", 0)
    mw = _mw()
    bias = mw.get("grudge_bias", 0)
    cap = mw.get("cap", 6)
    decay = mw.get("decay_games", 5)
    for p in g.players:
        me = pkey(g, p)
        if not me:
            continue
        prof = data.get(me, {})
        cur = g.beliefs.setdefault(p.id, {})
        reasons = g.belief_reasons.setdefault(p.id, {})
        for gr in prof.get("grudges", []):
            if gn - gr.get("game", 0) > decay:
                continue  # 旧怨衰减失效
            tgt = next((q for q in g.players if pkey(g, q) == gr.get("target")), None)
            if tgt is None or tgt.id == p.id:
                continue
            if bias > 0:
                cur[tgt.id] = min(cur.get(tgt.id, 5) + bias, cap)
                reasons[tgt.id] = f"旧怨（仅作关注先验）：{gr.get('reason', '')}"

