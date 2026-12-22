# -*- coding: utf-8 -*-
"""无源件补写（v3.15 M-07）｜契约来源：消费方 decisions.ai_speech（user += f"\\n观察任务：{focus.speech_focus(g, p)}。围绕它给出具体判断。"）。
speech_focus(g, p) -> str：按局面结构给一句观察任务——输入不同输出不同（反公式化核心：局面驱动，不写死句式）。
优先级：①本座有报验记录→先给信息 ②本座被公开指认→回应 ③警长已归票→围绕归票表态 ④首日首条→表立场 ⑤有死亡信息→盘死讯 ⑥其余→按存活数给轮次任务。
纯函数、零 LLM、不抛；不改 STATE_KEYS。"""
from __future__ import annotations
import config
def speech_focus(g, p) -> str:
    """按局面结构给一句观察任务。输入：g、发言者；输出：任务串；不抛。"""
    checks = [e for e in g["night_log"] if e.get("actor") == p.id and e.get("kind") in ("验", "通灵", "石像鬼查", "守墓")]
    if checks and p.role in ("预言家", "通灵师", "石像鬼", "守墓人"):
        e = checks[-1]
        return f"你有一条尚未公开的查验信息（第{e['night']}夜{e['target']}号={e['result']}）——决定是否报、怎么报"
    attackers = (g["recent_attacks"].get(p.id) or [])[-3:]
    if attackers:
        return f"{'、'.join(f'{a}号' for a in attackers)}刚公开指认你——回应他的依据，别回避"
    call = g.get("sheriff_call")
    if call:
        return f"警长已归票{call}号——你跟不跟，给出你自己的理由"
    if g["day"] == 1 and not any(s.get("tag") == "发言" for s in g["speeches"]):
        return "开局首条发言：先给立场（你现在的首要怀疑与依据），别急着定性"
    deads = [d for d in g.deaths if d["day"] == g["day"]]
    if deads:
        return f"昨夜{deads[-1]['pid']}号倒牌——从死讯与票型推一刀口意图"
    alive_n = len([q for q in g.players if q.alive])
    return f"还剩{alive_n}人存活——盘一轮票型，给一个最可疑位和一个暂保位"
