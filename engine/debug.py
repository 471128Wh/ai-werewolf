# -*- coding: utf-8 -*-
"""N22-15 调试台内核（v22.0-snap-007，P2）：单步推进／覆盖／分叉＋混沌注入共用接口；开关默认关。
契约（不抛）：
- DEBUG_ENABLED 默认 False：关闭时 step/apply_override/inject_fault 均返回提示不改对局（web 仅在 DEBUG_ON 时注册路由）。
- step(g) -> str：推进一个相位（day 0 或白天→夜；否则→昼）；comm=None。
- apply_override(g, key, value) -> bool：仅 STATE_KEYS 白名单键；值经 literal_eval 解析（失败按字符串）。
- fork(g) -> Game：deepcopy 分叉（与 /debug/fork 共用）。
- inject_fault(g, kind, **detail) -> dict：混沌注入点（kind: empty_response|lag），开关关 → {"injected": False}；
  注入经包装 Decider，restore() 恢复。"""
from __future__ import annotations
import ast
import copy
import time

DEBUG_ENABLED = False
_restorers: list = []


def step(g) -> str:
    """单步推进：day 0 或当前为白天 → 跑夜；否则跑昼。输入：g；输出：摘要串；不抛。"""
    if not DEBUG_ENABLED:
        return "DEBUG_ENABLED=False（默认关）"
    from engine import night, day
    if g.winner:
        return "对局已结束"
    if g["day"] == 0 or g["phase"] == "白天":
        night.run_night(g, None)
        what = f"第{g['day']}夜"
    else:
        day.run_day(g, None)
        what = f"第{g['day']}天"
    return f"已推进：{what}；胜负：{g.winner or '未定'}"


def apply_override(g, key: str, value) -> bool:
    """覆盖白名单状态键。输入：g、键、值（字面量可解析则按原类型）；输出：是否生效；不抛。"""
    if not DEBUG_ENABLED:
        return False
    from engine.types import STATE_KEYS
    if key not in STATE_KEYS:
        return False
    try:
        parsed = ast.literal_eval(str(value))
    except Exception:  # noqa: BLE001 —— 非字面量按字符串
        parsed = str(value)
    g[key] = parsed
    return True


def fork(g):
    """分叉：深拷贝副本（原 g 不动）。"""
    return copy.deepcopy(g)


def restore() -> None:
    """撤销全部混沌注入（恢复原决策层）。"""
    from engine import ports
    while _restorers:
        _restorers.pop()()
    ports.reset() if ports._decider is None else None  # noqa: B018 —— 占位说明：恢复由各注入回调完成


def inject_fault(g, kind: str, **detail) -> dict:
    """混沌注入点（Q-39）：empty_response（后续 n 次 AI 决策回空串）／lag（每次决策 sleep 秒）。开关关 → 不注入。"""
    if not DEBUG_ENABLED:
        return {"injected": False, "reason": "DEBUG_ENABLED=False"}
    from engine import ports
    try:
        inner = ports.get()
    except RuntimeError as e:
        return {"injected": False, "reason": str(e)[:60]}

    class _Fault:
        def __init__(self, n, lag):
            self.n, self.lag = n, lag

        def ai_decide(self, g_, p, phase, extra_task="", temperature=None, max_tokens=None):
            if self.lag:
                time.sleep(self.lag)
            if self.n > 0:
                self.n -= 1
                return {"content": ""}
            return inner.ai_decide(g_, p, phase, extra_task, temperature, max_tokens)

        def ai_speech(self, g_, p, phase="发言", prev=None, prev2=None):
            return {"text": "", "emotion": None, "read": None} if self.n > 0 and (self.__setattr__("n", self.n - 1) or True) else inner.ai_speech(g_, p, phase, prev, prev2)

        def tag_speech_emotion(self, g_, pid, pe):
            return inner.tag_speech_emotion(g_, pid, pe)

        def store_emotion_read(self, g_, p, er):
            return inner.store_emotion_read(g_, p, er)

        def wolf_channel_round(self, g_, actors):
            return inner.wolf_channel_round(g_, actors)
    fault = _Fault(int(detail.get("n", 1)), float(detail.get("lag", 0.0)))
    ports.install_fake(fault)
    _restorers.append(lambda: ports.install_fake(inner))
    return {"injected": True, "kind": kind}
