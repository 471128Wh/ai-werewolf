# -*- coding: utf-8 -*-
"""N22-13 实时观战解说（v22.0-snap-007，P1）：commentator prompt 只喂公开事件；SSE 游标契约；开关默认关；防剧透过滤。
契约（零 LLM、不抛；LLM 调用由 web 经 llm.ask_messages 做）：
- public_events(g) -> list[dict]：只含公开记录（死讯含死因不含身份／票型与归票／公开发言／竞选状态与上警名单／警徽流向／自爆计数）；
  绝不含 night_log 私密项、刀口、狼队黑板、情绪、信念、判读。
- cursor_state(g) -> int：单调游标（公开发言＋票＋死讯条数）；since(events, cursor) -> 新增事件。
- build_prompt(events, phase) -> str：解说 prompt（只转述公开事件，不推断身份，不剧透）；COMMENTARY_ON 默认 False（关→无解说）。
- is_spoiler_free(text) -> bool／filter_line(text) -> str：防剧透——含狼队/刀口/底牌/验人结果等私密模式即过滤。
- SSE 背压与重连契约：客户端带 Last-Event-ID＝cursor_state；服务端 since(cursor) 增量推送（第21包路由消费）。"""
from __future__ import annotations
import re

COMMENTARY_ON = False  # 开关：默认关＝无解说
SSE_MAX_EVENTS = 50  # 背压：单次推送最多 50 条（超出按最新截断）
_SPOILER = re.compile(r"(狼队|刀口|你的队友|验了.{0,6}(是狼|好人)|底牌|狼人阵营|昨夜刀|恐惧了|摄梦目标|守墓人验尸|学习)")


def public_events(g) -> list:
    """公开事件流（按时间序近似：死讯→票→发言→竞选/警徽/自爆）。"""
    out = [{"t": "death", "day": d.get("day"), "pid": d.get("pid"), "cause": d.get("cause")} for d in g.deaths]
    for v in g.votes:
        d = dict(v) if hasattr(v, "keys") else dict(v)
        out.append({"t": "vote", "day": d.get("day"), "kind": d.get("kind"), "tally": d.get("tally"), "call": d.get("call"), "caller": d.get("caller"), "runners": list(d.get("runners") or [])})
    for s in g["speeches"]:
        out.append({"t": "speech", "day": s.get("day"), "pid": s.get("pid"), "tag": s.get("tag"), "text": str(s.get("text") or "")[:120]})
    out.append({"t": "election", "state": g.get("election_state"), "runners": list(g.get("election_runners") or [])})
    out.append({"t": "badge", "flow": [f"{e.get('from')}→{e.get('to')}" for e in (g.get("sheriff_flow") or [])][-3:]})
    out.append({"t": "detonations", "n": int(g.get("detonations_total") or 0)})
    return out


def cursor_state(g) -> int:
    """单调游标：公开发言＋票＋死讯条数（重连带 Last-Event-ID）。"""
    return len(g["speeches"]) + len(g.votes) + len(g.deaths)


def since(events: list, cursor: int) -> list:
    """增量：按游标取新增（背压：最多 SSE_MAX_EVENTS 条）。"""
    return list((events or [])[max(0, int(cursor)):][:SSE_MAX_EVENTS])


def build_prompt(events: list, phase: str = "白天") -> str:
    """解说 prompt：只转述公开事件，不推断身份、不剧透；两句话以内，口吻像解说。"""
    lines = []
    for e in (events or [])[:SSE_MAX_EVENTS]:
        t = e.get("t")
        if t == "death":
            lines.append(f"第{e.get('day')}天{e.get('pid')}号倒牌（{e.get('cause')}）")
        elif t == "vote":
            lines.append(f"第{e.get('day')}天{e.get('kind')}：{e.get('tally') or '—'}" + (f"，警长归票{e.get('call')}号" if e.get("call") else ""))
        elif t == "speech":
            lines.append(f"第{e.get('day')}天{e.get('pid')}号[{e.get('tag') or '发言'}]：{e.get('text')}")
        elif t == "election":
            lines.append(f"竞选状态 {e.get('state')}；上警 {e.get('runners') or '—'}")
        elif t == "badge":
            lines.append(f"警徽流向 {e.get('flow') or '—'}")
        elif t == "detonations":
            lines.append(f"自爆 {e.get('n')} 次")
    return ("你是狼人杀观战解说。只依据下列公开事件，用两句话解说当前局势，口吻自然像真人解说；"
            "不得推断任何人的身份、不得剧透夜间信息、不得编造事件。\n【公开事件】\n" + "\n".join(lines) + "\n只回解说正文。" if lines else "")


def is_spoiler_free(text: str) -> bool:
    """防剧透：无私密模式即通过。"""
    return not _SPOILER.search(str(text or ""))


def filter_line(text: str) -> str:
    """过滤含剧透的句子（句级删除；全被删→回空串，调用方跳过推送）。"""
    out = [s for s in re.split(r"(?<=[。！？])", str(text or "")) if s.strip() and not _SPOILER.search(s)]
    return "".join(out)
