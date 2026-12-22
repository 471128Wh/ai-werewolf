# -*- coding: utf-8 -*-
"""N22-14 反事实分支分析（v22.0-snap-007，P1）：branch function＋只读不写回＋N 步上限。
契约（不抛；副本推进，原 g 不动）：
- CF_ENABLED 默认 False（开关：关→branch 返回 disabled 提示；调用方 web /api/compare 已另设 CF_ON 同口径）。
- baseline(g, seat) -> dict：该座位决策快照＋胜负＋天数。
- branch(g, seat, override, steps=MAX_STEPS) -> dict：deepcopy 副本上，把 seat 的 ai_decide 原文覆盖为 override，
  推进 ≤steps 个昼夜（comm=None）；结束恢复原 decider；返回 {"decisions", "winner", "days", "deaths"}。
- diff(base, alt) -> list：经 timeline.compare_decisions 配对（parsed 不同即列）。
- 限制：副本推进只走 FakeDecider/当前注入决策层；decider 未注入 → {"error"}。"""
from __future__ import annotations
import copy

CF_ENABLED = False
MAX_STEPS = 2


def baseline(g, seat: int) -> dict:
    from engine import glog
    return {"decisions": glog.query(g, actor=seat), "winner": g.winner, "days": g["day"]}


class OverrideDecider:
    """包装 Decider：seat 的 ai_decide 返回 override 原文；其余相位与五方法委托 inner。"""
    def __init__(self, inner, seat: int, override: str):
        self.inner, self.seat, self.override = inner, seat, override

    def ai_decide(self, g, p, phase, extra_task="", temperature=None, max_tokens=None):
        if p.id == self.seat and self.override:
            return {"content": self.override}
        return self.inner.ai_decide(g, p, phase, extra_task, temperature, max_tokens)

    def ai_speech(self, g, p, phase="发言", prev=None, prev2=None):
        return self.inner.ai_speech(g, p, phase, prev, prev2)

    def tag_speech_emotion(self, g, pid, pe):
        return self.inner.tag_speech_emotion(g, pid, pe)

    def store_emotion_read(self, g, p, er):
        return self.inner.store_emotion_read(g, p, er)

    def wolf_channel_round(self, g, actors):
        return self.inner.wolf_channel_round(g, actors)


def branch(g, seat: int, override: str, steps: int = MAX_STEPS) -> dict:
    """反事实分支：副本上推进（只读不写回）。输入：g、座位、覆盖原文、步数；输出：dict；不抛。"""
    if not CF_ENABLED:
        return {"error": "CF_ENABLED=False（默认关）"}
    from engine import night, day, state, ports, glog
    try:
        inner = ports.get()
    except RuntimeError as e:
        return {"error": str(e)[:60]}
    g2 = copy.deepcopy(g)
    over = OverrideDecider(inner, seat, str(override or ""))
    ports.install_fake(over)
    try:
        for _ in range(max(1, int(steps))):
            night.run_night(g2, None)
            if state.check_win(g2):
                break
            day.run_day(g2, None)
            if state.check_win(g2):
                break
    except Exception as e:  # noqa: BLE001 —— 分支失败带回原因，不影响原局
        return {"error": str(e)[:80]}
    finally:
        ports.install_fake(inner)  # 恢复：原 g 与决策层不被改写
    return {"decisions": glog.query(g2, actor=seat), "winner": g2.winner, "days": g2["day"], "deaths": [dict(d) if hasattr(d, "keys") else d for d in g2.deaths]}


def diff(base: dict, alt: dict) -> list:
    """并列对比：按 (day, kind, actor) 配对，parsed 不同即列。输入：baseline 与 branch 输出；输出：列表；不抛。"""
    from engine import timeline
    return timeline.compare_decisions((base or {}).get("decisions", []), (alt or {}).get("decisions", []))
