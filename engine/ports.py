# -*- coding: utf-8 -*-
"""依赖倒置：engine 不 import agents；决策层运行期注入。
v1.2（C-06）：评审通道同走注入——install_review(ask, ballot) 由生产入口（postgame/eval/web）注入。
v21.0 snap-004：X-09 install(decisions)；A-06 sink（复盘结果回写跨局档案）。
v22.0-snap-007（阶段 8）：
- S22-01：Decider Protocol 显式化（五方法契约；零 Any）；评审通道 Callable 类型注解。
- S22-02：install_parser／parser()——结构化输出解析器开关（默认 RegexParser＝旧正则路径；StructuredParser 由 decisions 第16包接线；
  两解析器同一输入同一 content——对照测试在 tests/contracts）。
- A22-04：TALK_MODE（sequential 默认｜simultaneous）＋Semaphore（并发上限 6）；ask_many 纯编排——默认串行与逐座位调用结果一致。
- E-10：get() 保留（测试契约 ports.get()）；生产入口一律 install(decisions)——全局访问器登记在 enums.DEAD_CONFIG，不新增全局。
测试用 install_fake(FakeDecider)；生产入口 install(decisions)。"""
from __future__ import annotations
import threading
from typing import Callable, Protocol
from engine import actions

TALK_MODE = "sequential"  # A22-04：默认串行（零行为变化）；"simultaneous" 时 ask_many 并行采集
_SEM = threading.Semaphore(6)  # A22-04：并发上限


class Decider(Protocol):
    """决策层五方法契约（S22-01）：FakeDecider 与 agents.decisions 均满足。"""
    def ai_decide(self, g, p, phase: str, extra_task: str = "", temperature: float | None = None, max_tokens: int | None = None) -> dict: ...
    def ai_speech(self, g, p, phase: str = "发言", prev: str | None = None, prev2: str | None = None) -> dict: ...
    def tag_speech_emotion(self, g, pid: int, pe) -> None: ...
    def store_emotion_read(self, g, p, er: dict) -> bool: ...
    def wolf_channel_round(self, g, actors: list) -> None: ...


_decider: Decider | None = None
_review: dict = {"ask": None, "ballot": None, "sink": None}


def install(d: Decider) -> None:
    """生产入口注入决策层（agents.decisions）。输入：满足 Decider 协议的对象；输出：None。"""
    global _decider
    _decider = d


def install_fake(d: Decider) -> None:
    global _decider
    _decider = d


def reset() -> None:
    global _decider
    _decider = None
    _review["ask"] = None
    _review["ballot"] = None
    _review["sink"] = None
    actions.install_parser(actions.default_parser())  # S22-02：复位到旧路径


def get() -> Decider:
    if _decider is None:
        raise RuntimeError("decider 未注入——测试用 install_fake，生产入口 install(decisions)")
    return _decider


def install_parser(p) -> None:
    """S22-02：安装结构化输出解析器（StructuredParser｜RegexParser）；默认 RegexParser。"""
    actions.install_parser(p)


def parser():
    """当前解析器（decisions 归一化入口；默认 RegexParser.normalize 恒 None＝旧路径）。"""
    return actions.current_parser()


def _set_phase(phase: str) -> None:
    'A22-02：相位成本账本上下文——经注入的决策器设置（有则设，无则略；engine 不 import agents）。'
    fn = getattr(get(), 'set_phase', None)
    if callable(fn):
        fn(phase)


def ask_decide(g, p, phase, extra_task="", temperature=None, max_tokens=None):
    _set_phase(phase) # A22-02：相位成本账本上下文（经注入决策器；engine 不 import agents）
    return get().ai_decide(g, p, phase, extra_task=extra_task, temperature=temperature, max_tokens=max_tokens)


def ask_many(g, actors: list, phase: str, task_fn: Callable, temperature: float | None = None, max_tokens: int | None = None) -> dict:
    """A22-04：多座位采集编排。输入：g/actors/相位/任务函数/可选温度与 token；输出：{pid: 决策 dict}；不抛。
    TALK_MODE=sequential（默认）：逐座位串行——与逐个 ask_decide 结果一致；simultaneous：线程池并行，受 Semaphore 限流。"""
    if TALK_MODE != "simultaneous" or len(actors) <= 1:
        return {w.id: ask_decide(g, w, phase, task_fn(w), temperature, max_tokens) for w in actors}
    from concurrent.futures import ThreadPoolExecutor

    def one(w):
        with _SEM:
            return w.id, ask_decide(g, w, phase, task_fn(w), temperature, max_tokens)
    with ThreadPoolExecutor(max_workers=min(6, len(actors))) as ex:
        return dict(ex.map(one, actors))


def ask_speech(g, p, phase="发言", prev=None, prev2=None):
    _set_phase(phase) # A22-02：相位成本账本上下文（经注入决策器；engine 不 import agents）
    return get().ai_speech(g, p, phase=phase, prev=prev, prev2=prev2)


def tag_emotion(g, pid, pe):
    return get().tag_speech_emotion(g, pid, pe)


def store_read(g, p, er):
    return get().store_emotion_read(g, p, er)


def wolf_channel_round(g, actors):
    return get().wolf_channel_round(g, actors)


def install_review(ask: Callable | None = None, ballot: Callable | None = None, sink: Callable | None = None) -> None:
    """评审通道注入（C-06＋A-06）：ask(kind, messages)->str；ballot(ask, voter, view, others, all_pids)；
    sink(archive, result)->None（复盘结果回写；None＝跳过）。"""
    if ask is not None:
        _review["ask"] = ask
    if ballot is not None:
        _review["ballot"] = ballot
    if sink is not None:
        _review["sink"] = sink


def review_channels():
    return _review["ask"], _review["ballot"]


def review_sink():
    """A-06：复盘结果回写器；未注入 → None。"""
    return _review["sink"]
