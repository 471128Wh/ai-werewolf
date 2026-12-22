# -*- coding: utf-8 -*-
"""D-07／D22-04 警徽流（v21.0 snap-004 层 4；v22.0-snap-007 硬规则）：AI 跳身份时给交接顺序——目标经 E-02 数据库画像推导，不写死座号、不套模板。
目标表（任务书 §7.3）：验到查杀→最会复盘的人（logic 高）；验到金水→最会拉票的人（lead 高）；双预言家→后置位；
女巫遗言→最可能是狼的（按局内嫌疑度）；猎人枪口→跳得最像的（声明身份者）。
11 号（人类）视为普通目标位——可接警徽（裁决），不特殊化；人类档案键固定为“你”。警徽流口信已否决——本模块不产生口信内容。
v22.0-snap-007（D22-04 硬规则）：validate_flow(text, order)——含"警徽流"且按顺序提到目标；不达标 AI 重生成一次，仍不达标用确定性兜底（_fallback_flow）；
触发点在 day._maybe_badge_flow（Z-16 肯定跳身份／Z-17 文本过四闸）。
契约：
- badge_flow(g, comm, seer, kind) -> str：人类返回提示串、AI 返回生成文本（硬规则后）。
- targets(g, kind, db=None) -> list[int]：按 kind 推导目标顺序（画像缺→50 分→按座位序排后）。
- validate_flow(text, order) -> list[str]；(_fallback_flow(order) + "依据：E-02 画像与局内公开记录（目标可追溯）。") -> str。
"""
from __future__ import annotations
import config
from engine.types import by_id
from engine.state import alive
from engine import database, ports

_FLOW_SAMPLE = "学习样例（非模板，禁止照抄）：我是预言家。昨晚验的是X号，X号是狼。警徽流：先给__号，__号没了给__号。今天投X号，别分票。"


def _profile_rank(db, g, dim: str) -> list:
    """按画像维度降序返回座位列表（无档案→50 排后）；人类以“你”为档案键（可被画像排序选中）。"""
    per = g.personas
    scored = []
    for q in alive(g):
        name = (per.get(q.id) or {}).get("name") or ("你" if q.human else None)
        prof = database.profile(db, name) if name else {}
        scored.append((q.id, float((prof.get("dims") or {}).get(dim, 50.0)) if prof else 50.0))
    return [pid for pid, _ in sorted(scored, key=lambda t: (-t[1], t[0]))]


def targets(g, kind: str, db=None) -> list:
    """警徽流目标顺序。输入：g/场景 kind/可选 db；输出：座位列表（2–3 个，可含 11 号）；不抛。"""
    db = db if db is not None else database.load()
    me = next((p for p in alive(g) if p.role == "预言家"), None)
    exclude = {me.id} if me else set()
    rank = {"查杀": _profile_rank(db, g, "logic"), "金水": _profile_rank(db, g, "lead")}.get(kind)
    if rank:
        return [pid for pid in rank if pid not in exclude][:3]
    if kind == "双预言家":
        return sorted([q.id for q in alive(g) if q.id not in exclude], reverse=True)[:3]  # 后置位：座位号大者优先
    if kind == "女巫":
        from engine import emotion
        susp = []
        for q in alive(g):
            if q.id in exclude:
                continue
            hits = sum(1 for s in g["speeches"] if any(t == q.id for t in emotion._attack_targets(str(s.get("text") or ""))))
            susp.append((q.id, hits))
        return [pid for pid, _ in sorted(susp, key=lambda t: (-t[1], t[0]))][:3]
    if kind == "猎人":
        from engine import memory
        idx = memory._claim_index(g)
        return [q.id for q in alive(g) if idx.get(q.id, {}).get("role") and q.id not in exclude][:3]
    return []


def validate_flow(text: str, order: list) -> list:
    """D22-04 硬规则校验：含'警徽流'且按顺序提到目标（首位必提；有次位必提）。输入：文本/顺序；输出：违规列表；不抛。"""
    errs: list = []
    t = str(text or "")
    if "警徽流" not in t:
        errs.append("缺'警徽流'")
    if order and f"{order[0]}号" not in t:
        errs.append(f"缺首位{order[0]}号")
    if len(order) > 1 and f"{order[1]}号" not in t:
        errs.append(f"缺次位{order[1]}号")
    return errs


def _fallback_flow(order: list) -> str:
    """确定性兜底（硬规则仍不达标时）：按顺序直给。"""
    s = f"我是预言家。警徽流：先给{order[0]}号"
    if len(order) > 1:
        s += f"，{order[0]}号没了给{order[1]}号"
    return s + "。"


def badge_flow(g, comm, seer, kind: str) -> str:
    """生成警徽流发言任务/文本（硬规则后）。输入：g/comm/预言家/场景；输出：发言串（人类＝提示串，AI＝LLM 文本；不达标＝兜底）；不抛。
    目标可追溯依据：每个目标附画像行（database.profile_line）或局内依据；无口信内容。"""
    db = database.load()
    order = targets(g, kind, db)
    if not order:
        return "（无可交接目标：全员出局或均不可信——警徽撕毁）"
    basis = [database.profile_line(db, ((g.personas.get(pid) or {}).get("name") or ("你" if by_id(g, pid).human else None))) for pid in order]
    basis_txt = "；".join(f"{pid}号←{b}" for pid, b in zip(order, basis))
    task = (f"你是预言家，给警徽流：交接顺序{order}。依据（画像或局内信息，可引用）：{basis_txt}。{_FLOW_SAMPLE}"
            " 用你自己的话给交接顺序，不要照抄样例；只回发言正文。")
    if seer.human:
        raw = comm.human_speech(f"警徽流：先给{order[0]}号，{order[0]}号没了给{order[1] if len(order) > 1 else '—'}号。依据：{basis_txt}") if comm else ""
        if validate_flow(raw, order) and comm:
            raw = comm.human_speech(f"警徽流发言须写明'警徽流'并按顺序{order}提到目标，请重说：")
        return "" if not comm else (raw if not validate_flow(raw, order) else (_fallback_flow(order) + "依据：E-02 画像与局内公开记录（目标可追溯）。"))
    a = ports.ask_decide(g, seer, "badge_flow", extra_task=task, temperature=0.7, max_tokens=150)
    text = str(a.get("content") or "")
    errs = validate_flow(text, order)
    if errs:
        a = ports.ask_decide(g, seer, "badge_flow", extra_task=f"上次发言未达标：{errs}。必须写明'警徽流'并按交接顺序{order}提到目标。只回发言正文。", temperature=0.5, max_tokens=150)
        text = str(a.get("content") or "")
        if validate_flow(text, order):
            text = (_fallback_flow(order) + "依据：E-02 画像与局内公开记录（目标可追溯）。")
    return text
