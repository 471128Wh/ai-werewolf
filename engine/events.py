# -*- coding: utf-8 -*-
"""S22-03 事件溯源（v22.0-snap-007）：Event 冻结类＋glog 事件 id＋fold 派生态（与 settle_chain 双轨，默认旧路径）。
契约：emit(g, kind, actor=None, **detail) -> Event；of(g) -> list[Event]；fold(src) -> dict（幂等：按 id 去重后聚合——同一事件重复投递结果不变；输入 g 或事件列表）；
replay_invariant(src) -> bool（事件序不变量：按 id 排序折叠 == 原序折叠）。
默认旧路径：生产写入仍走 settle_chain／night／day；本模块只读派生，不改任何既有写点（emit 接线：settle 第10包、night 第9包）。"""
from __future__ import annotations
from dataclasses import dataclass, field
from engine import glog


@dataclass(frozen=True)
class Event:
    id: int
    day: int
    phase: str
    kind: str
    actor: int | None
    detail: dict = field(default_factory=dict)
    seq: int = -1  # S22-03：序号＝id（单调递增）


def emit(g, ekind: str, actor: int | None = None, **detail) -> Event:
    """写一条带 id 的事件（经 glog.log_event 落 eval_meta.events）。"""
    rec = glog.log_event(g, ekind, actor, **{k: v for k, v in detail.items() if k != 'kind'})
    return Event(**rec, seq=rec["id"])


def of(g) -> list:
    """只读拷贝为 Event 列表。"""
    return [Event(**dict(e), seq=e["id"]) for e in glog.events(g)]


def _as_list(src) -> list:
    return list(src) if isinstance(src, list) else of(src)


def fold(src) -> dict:
    """派生态折叠（幂等）。输入：g 或事件列表；输出：dict；不抛。"""
    uniq: dict = {}
    for e in _as_list(src):
        uniq[e.id] = e
    out = {"deaths": [], "rejects": {}, "election": "pending", "detonations": 0, "knives": [], "shots": [], "votes": 0, "speeches": 0}
    for e in sorted(uniq.values(), key=lambda x: x.id):
        k, d = e.kind, (e.detail or {})
        if k == "death":
            out["deaths"].append({"pid": e.actor, "cause": d.get("cause"), "day": e.day})
        elif k == "schema_reject":
            out["rejects"][e.actor] = out["rejects"].get(e.actor, 0) + 1
        elif k == "election":
            out["election"] = d.get("to", out["election"])
        elif k == "detonate":
            out["detonations"] += 1
        elif k == "knife":
            out["knives"].append(d.get("target"))
        elif k == "shot":
            out["shots"].append(d.get("target"))
        elif k == "vote":
            out["votes"] += 1
        elif k == "speech":
            out["speeches"] += 1
    return out


def replay_invariant(src) -> bool:
    """事件序不变量：按 id 排序折叠 == 原序折叠（事件只追加、id 单调）。"""
    evs = _as_list(src)
    return fold(evs) == fold(sorted(evs, key=lambda x: x.id))
