# -*- coding: utf-8 -*-
"""C22-01 公共信息板 Public Board（v22.0-snap-007，P0）：跳身份／查杀／金水／票型／归票／死因／警徽流／警选／自爆按座位投影 ≤600 token。
契约（纯函数、零 LLM、不抛）：
- build(g) -> dict：只读公开记录（公开标签发言／votes／deaths（暗牌制不含身份）／sheriff_flow／竞选键）；
  缺记录的字段保持空——渲染标"未知"，不编造。
- project(board, seat) -> list[str]：按座位投影（先"关于你"，后全场事实）；只含公开事实——R22-07 以本函数输出为"可进 prompt"白名单。
- render(board, seat) -> str：模板渲染；BOARD_BUDGET=600（token≈字符保守口径；token_estimate 与 A22-02 同源）；超预算先去声明/报验/警徽流/上警行。
- lines_for_prompt(g, seat) -> str：消费入口（prompts 第16包接线，每个决策 prompt 调用点）。
Z-25（C-05 口径）：FEAR_SCOPE="神∪狼（含猎人）"为文档口径注记（E22-02 第26包同步）；fearable_seats(g) 只给数据不接线——
E22-01 据此销项·待封板 G-10 核；night._fear_action 现行行为（可恐任意存活者）不变。"""
from __future__ import annotations
import re
import config
from engine import emotion
from engine.parse import negates

BOARD_BUDGET = 600
FEAR_SCOPE = "神∪狼（含猎人）"  # Z-25 口径注记（文档同步 E22-02）
_PUBLIC_TAGS = ("发言", "警上发言", "警长PK", "PK", "遗言", "翻牌发言")
_SELF_CLAIM = re.compile(r"我(?:就|其实|真的|是)?(?:一名|一个|本局的)?(预言家|女巫|猎人|守卫|白痴|骑士|守墓人|摄梦人|通灵师|狼人|白狼王|狼王|梦魇|机械狼|石像鬼)")
_CHECK = re.compile(r"验(?:了|过|的是)?\s*(\d+)\s*号(?:是|为)?(狼人|好人|查杀|金水)?")
_FLOW = re.compile(r"警徽流")
_VOTE_KINDS = ("放逐", "放逐PK", "警长", "警长PK")


def token_estimate(text: str) -> int:
    """静态预算口径（字符≈token 保守计）。输入：文本；输出：int；不抛。"""
    return len(text)


def _public_speeches(g) -> list:
    return [s for s in (g.get("speeches") or []) if s.get("tag") in _PUBLIC_TAGS]


def _norm_check(res: str | None) -> str:
    return {"狼人": "查杀", "好人": "金水"}.get(res or "", res or "未知")


def build(g) -> dict:
    """公共板构建（纯函数）。输入：g；输出：dict（claims/checks/flows/attacks/votes/deaths/警徽/竞选）；不抛。"""
    claims, checks, flows = [], [], []
    attacks: dict[int, list[int]] = {}
    for s in _public_speeches(g):
        pid, day, txt = int(s["pid"]), int(s.get("day") or 0), str(s.get("text") or "")
        for m in _SELF_CLAIM.finditer(txt):
            if not negates(txt, m.group(0)):
                claims.append({"pid": pid, "day": day, "role": m.group(1), "snippet": txt[:60]})
        for m in _CHECK.finditer(txt):
            checks.append({"pid": pid, "day": day, "target": int(m.group(1)), "result": _norm_check(m.group(2)), "snippet": txt[:60]})
        if _FLOW.search(txt):
            flows.append({"pid": pid, "day": day, "snippet": txt[:80]})
        tg = emotion._attack_targets(txt)
        if tg:
            cur = attacks.setdefault(pid, [])
            cur.extend(t for t in tg if t not in cur)
    votes = []
    for v in g.votes:
        d = dict(v) if hasattr(v, "keys") else dict(v)
        if d.get("kind") in _VOTE_KINDS:
            votes.append({k: d.get(k) for k in ("day", "kind", "ballots", "tally", "call", "caller", "round")})
    deaths = [{"day": d.get("day"), "pid": d.get("pid"), "cause": d.get("cause")} for d in g.deaths]  # 暗牌制：不含身份
    return {"day": int(g["day"]), "claims": claims, "checks": checks, "flows": flows, "attacks": attacks, "votes": votes, "deaths": deaths, "sheriff": g.get("sheriff"), "sheriff_flow": list(g.get("sheriff_flow") or []), "call": g.get("sheriff_call"), "election_state": g.get("election_state") or "未知", "runners": list(g.get("election_runners") or []), "pk": list(g.get("pk_candidates") or []), "detonations": int(g.get("detonations_total") or 0)}


def project(board: dict, seat: int) -> list[str]:
    """按座位投影公开事实。输入：board、座位；输出：行列表（先"关于你"，后全场）；不抛。"""
    b = board
    head = f"第{b['day']}天｜警长：{b['sheriff']}号" if b.get("sheriff") else f"第{b['day']}天｜无警长（竞选{b.get('election_state')}）"
    out = [head + (f"｜归票{b['call']}号" if b.get("call") else "")]
    my_claims = [c for c in b["claims"] if c["pid"] == seat]
    out.append(f"你({seat}号)的公开声明：" + ("；".join(f"D{c['day']}:{c['role']}" for c in my_claims[-3:]) if my_claims else "无身份声明"))
    my_checks = [c for c in b["checks"] if c["pid"] == seat]
    if my_checks:
        out.append("你的报验：" + "；".join(f"D{c['day']}验{c['target']}号={c['result']}" for c in my_checks[-4:]))
    about = [c for c in b["checks"] if c["target"] == seat]
    if about:
        out.append("关于你的报验：" + "；".join(f"{c['pid']}号称D{c['day']}验你={c['result']}" for c in about[-4:]))
    acc = sorted(pid for pid, ts in b["attacks"].items() if seat in ts)
    if acc:
        out.append("公开指控过你：" + "、".join(f"{a}号" for a in acc))
    mine = [(v["day"], (v.get("ballots") or {}).get(seat)) for v in b["votes"] if (v.get("ballots") or {}).get(seat)]
    if mine:
        out.append("你的放逐票：" + "；".join(f"D{d}→{t}号" for d, t in mine[-4:]))
    claims = [c for c in b["claims"] if c["pid"] != seat]
    if claims:
        out.append("身份声明：" + "；".join(f"{c['pid']}号={c['role']}(D{c['day']})" for c in claims[-6:]))
    checks = [c for c in b["checks"] if c["pid"] != seat and c["target"] != seat]
    if checks:
        out.append("报验记录：" + "；".join(f"{c['pid']}号称验{c['target']}号={c['result']}(D{c['day']})" for c in checks[-6:]))
    for v in b["votes"][-3:]:
        out.append(f"D{v['day']} {v['kind']}：{v.get('tally') or '—'}" + (f"（归票{v['call']}号）" if v.get("call") else ""))
    if b["deaths"]:
        out.append("死讯（暗牌不亮身份）：" + "；".join(f"D{d['day']}{d['pid']}号={d['cause']}" for d in b["deaths"][-6:]))
    if b["flows"]:
        out.append("警徽流声明：" + "；".join(f"{f['pid']}号(D{f['day']})" for f in b["flows"][-3:]))
    if b["sheriff_flow"]:
        out.append("警徽流向：" + "；".join(f"{e.get('from')}→{e.get('to')}" for e in b["sheriff_flow"][-4:]))
    if b["runners"]:
        out.append("上警：" + "、".join(f"{r}号" for r in b["runners"]))
    if b["detonations"]:
        out.append(f"自爆次数：{b['detonations']}")
    return out


def render(board: dict, seat: int, budget: int = BOARD_BUDGET) -> str:
    """渲染并在预算内：超预算依次去 身份声明/报验记录/警徽流/警徽流向/上警 行，再硬截。输入：board、座位、预算；输出：str；不抛。"""
    lines = project(board, seat)
    out = "\n".join(lines)
    for key in ("身份声明：", "报验记录：", "警徽流声明：", "警徽流向：", "上警：", "D"):
        if token_estimate(out) <= budget:
            return out
        lines = [l for l in lines if not l.startswith(key)]
        out = "\n".join(lines)
    return out[:budget]


def lines_for_prompt(g, seat: int) -> str:
    """消费入口：每个决策 prompt 调用点（prompts 第16包接线）。"""
    return render(build(g), seat)


def fearable_seats(g) -> list[int]:
    """Z-25 口径数据：可恐范围＝神职∪狼队（含猎人）的存活座位——只给数据不接线（E22-01 销项·待封板 G-10 核）。"""
    return [p.id for p in g.players if p.alive and (p.role in config.GOD_ROLE_NAMES or p.role in config.WOLF_ROLE_NAMES)]
