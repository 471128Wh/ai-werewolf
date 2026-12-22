# -*- coding: utf-8 -*-
"""G-03 结构化日志框架（v21.0 snap-004 层 1）：刀口决策、发言、投票、决策快照可检索。
存储：g["eval_meta"]["snapshots"]（决策快照，SNAPSHOT_FIELDS 9 字段）与 g["eval_meta"]["events"]（EVENT_FIELDS＋id）——
eval_meta 为既有状态键（meta 域），不新增键；全部基本类型，to_dict/JSON 友好。
快照口径（B-01"思考过程"）：raw＝LLM 原始回复全文；parsed＝解析后行动；basis＝依据字段（任务/理由/夜聊引用）；
state＝内部状态快照（情绪/信念前三/笔记数/人设）——模型不输出推理段时以依据＋状态呈现。
写入点：agents.decisions.ai_decide／ai_speech（decide／speech）、day._collect_ballots（vote）、
night._wolf_round（knife）、engine.schema.reject（schema_reject）。入档：scoring.build_archive 经 attach 复制到 GameArchive.snapshots／events（B-01/E-02 复盘可回看）。
v22.0-snap-007（S22-03）：事件带递增 id（evs 列表下标，单调）；events(g) 只读访问供 engine.events.fold（默认旧路径不变）。
只读边界：观察面板只读；prompts 不引用本模块（不进任何 AI 提示词）。"""
from __future__ import annotations
from engine import emotion

KINDS = ("decide", "speech", "vote", "knife", "schema_reject")
SNAPSHOT_FIELDS = ("t", "day", "phase", "kind", "actor", "basis", "raw", "parsed", "state")
EVENT_FIELDS = ("id", "day", "phase", "kind", "actor", "detail", "seq")
RAW_CAP = 4000


def _lists(g) -> tuple[list, list]:
    """取（必要时建）快照列与事件列。输入：g；输出：(snapshots, events)；不抛。"""
    em = g.setdefault("eval_meta", {})
    return em.setdefault("snapshots", []), em.setdefault("events", [])


def snapshot_state(g, p) -> dict:
    """内部状态快照：情绪／信念前三／笔记数／人设名。输入：g、Player；输出：dict；不抛。"""
    b = g.beliefs.get(p.id, {})
    top = sorted(b.items(), key=lambda kv: -kv[1])[:3]
    per = g.personas.get(p.id) or {}
    return {"mood": emotion.mood_of(g, p.id), "beliefs_top": [f"{t}号{s}" for t, s in top], "notes": len(g["memory_notes"].get(p.id, [])), "persona": per.get("name", "你" if p.human else "")}


def log_decision(g, kind: str, actor: int, basis: str, raw: str, parsed, state: dict | None = None) -> dict:
    """写一条决策快照。输入：种类(KINDS)、行为者、依据、原始回复、解析后行动、状态快照；
    输出：快照 dict（已入列，t 为局内序号）；不抛。"""
    snaps, _ = _lists(g)
    rec = {"t": len(snaps), "day": g["day"], "phase": g["phase"], "kind": kind, "actor": actor, "basis": str(basis or "")[:80], "raw": str(raw or "")[:RAW_CAP], "parsed": str(parsed)[:120], "state": dict(state or {})}
    snaps.append(rec)
    return rec


def log_event(g, kind: str, actor: int | None = None, **detail) -> dict:
    """写一条事件（非决策：schema 拒绝、状态机迁移等）。输入：g、kind、可选 actor、detail 键值；
    输出：事件 dict（id＝事件列下标，单调递增）；不抛。"""
    _, evs = _lists(g)
    rec = {"id": len(evs), "day": g["day"], "phase": g["phase"], "kind": kind, "actor": actor, "detail": {k: str(v)[:80] for k, v in detail.items()}}
    evs.append(rec)
    return rec


def events(g) -> list:
    """事件列只读拷贝（S22-03）。输入：g；输出：list[dict]；不抛。"""
    _, evs = _lists(g)
    return [dict(e) for e in evs]


def query(g, kind: str | None = None, actor: int | None = None, day: int | None = None) -> list:
    """检索快照：kind／actor／day 任一过滤；返回拷贝列表（只读语义，不暴露原 dict）。"""
    snaps, _ = _lists(g)
    return [dict(s) for s in snaps if (kind is None or s["kind"] == kind) and (actor is None or s["actor"] == actor) and (day is None or s["day"] == day)]


def attach(a, g) -> None:
    """入 GameArchive（B-01/E-02 复盘可回看）：快照与事件整体拷贝到 a.snapshots／a.events。"""
    snaps, evs = _lists(g)
    a.snapshots = [dict(s) for s in snaps]
    a.events = [dict(e) for e in evs]
