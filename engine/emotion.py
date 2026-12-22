# -*- coding: utf-8 -*-
"""无源件补写（v3.15 M-04；三份包未到、硬盘无源文——按契约补写）｜契约来源：消费方 night／settle／day／glog／scoring／prompts／learning＋测试（test_emotion 9 例）。
情绪模型：每人 {mood, intensity, cause}；SHOW_MOODS 可公开；每晚衰减；事件驱动更新（夜死／放逐／发言攻击／票型／警长当选）。
互不知晓者之死不惊动队友（双向隔离）；好人夜死全体存活者警惕（X-03，与身份无关）。_attack_targets 供 scoring.lead_score 与 day 复用。"""
from __future__ import annotations
import re
import config

SHOW_MOODS = ("愤怒", "焦虑", "紧张", "不服", "警惕", "自信")
_ACCUSE = re.compile(r"(\d+)\s*号(?:是|就是|像|为)\s*(?:狼人|狼|查杀|坏人)")
_VOTE = re.compile(r"(?:投|归票|票给)\s*(\d+)\s*号")
_NEG = ("不", "没", "别", "非")
_BREAK = "，,。！？；;、"


def mood_of(g, pid) -> str:
    """读当前情绪名。输入：g、座位；输出：str；不抛。"""
    return str(g["emotions"][pid]["mood"])


def set_mood(g, pid, mood, cause, intensity) -> None:
    """写情绪（含因由与强度）。输入：g/座位/情绪/因由/强度；输出：None；不抛。"""
    g["emotions"][pid] = {"mood": mood, "intensity": int(intensity), "cause": str(cause)}


def emotion_text(g, viewer) -> str:
    """私密信息区情绪行：可公开情绪＋因由；平静只出'平静'。"""
    e = g["emotions"][viewer.id]
    if e["mood"] == "平静":
        return "平静"
    return e["mood"] + (f"（{e['cause']}）" if e.get("cause") else "")


def decay(g) -> None:
    """每晚衰减：全部回平静。"""
    for pid in g["emotions"]:
        g["emotions"][pid] = {"mood": "平静", "intensity": 0, "cause": ""}


def _neg_before(t, pos) -> bool:
    start = max(t.rfind(ch, 0, pos) for ch in _BREAK) + 1
    return any(w in t[start:pos] for w in _NEG)


def _attack_targets(text) -> list:
    """公开指认目标：'X号是狼／查杀'与'投X号'（否定句不计；越界座位由调用方过滤）。输入：发言；输出：list[int]；不抛。"""
    out: list = []
    for rx in (_ACCUSE, _VOTE):
        for m in rx.finditer(text or ""):
            t = int(m.group(1))
            if not _neg_before(text, m.start()) and t not in out:
                out.append(t)
    return out


def _informed_teammates(g, exclude):
    return [q for q in g.players if q.alive and q.id != exclude and q.role in config.WOLF_TEAM_ROLES]


def on_night_deaths(g, deaths) -> None:
    """夜死：互不知晓者之死不惊动队友；知情狼之死→队友焦虑；好人夜死→全体存活者警惕（X-03）。"""
    for dead in deaths:
        if dead.role in config.SMALL_WOLF_ROLES:
            continue
        if dead.role in config.WOLF_ROLE_NAMES:
            for q in _informed_teammates(g, dead.id):
                set_mood(g, q.id, "焦虑", f"{dead.id}号夜里倒牌", 1)
            continue
        for q in g.players:
            if q.alive:
                set_mood(g, q.id, "警惕", "昨夜有人被刀", 1)


def on_exile(g, exiled, voters) -> None:
    """放逐：互不知晓者被放逐不惊动队友；知情狼被放逐→队友焦虑；好人被放逐→投票者自信、其余警惕。"""
    if exiled.role in config.SMALL_WOLF_ROLES:
        return
    if exiled.role in config.WOLF_ROLE_NAMES:
        for q in _informed_teammates(g, exiled.id):
            set_mood(g, q.id, "焦虑", f"{exiled.id}号被放逐", 1)
        return
    for q in g.players:
        if not q.alive:
            continue
        if q.id in voters:
            set_mood(g, q.id, "自信", f"放逐了{exiled.id}号", 1)
        else:
            set_mood(g, q.id, "警惕", f"{exiled.id}号被放逐", 1)


def on_speech_attacks(g, pid, txt) -> None:
    """发言攻击：被指认者按身份反应（狼→警惕／好人→愤怒）；越界座位忽略；发言者不受影响。"""
    for t in _attack_targets(txt):
        if not (1 <= t <= 12) or t == pid:
            continue
        q = next((x for x in g.players if x.id == t), None)
        if q is None or not q.alive:
            continue
        if q.role in config.WOLF_ROLE_NAMES:
            set_mood(g, t, "警惕", f"{pid}号指认你", 1)
        else:
            set_mood(g, t, "愤怒", f"{pid}号指认你", 1)


def on_vote_result(g, weights, leader) -> None:
    """票型结果：唯一领先者自信；无领先不变。"""
    if leader is not None and 1 <= leader <= 12:
        set_mood(g, leader, "自信", "票型领先", 1)


def on_sheriff_elected(g, winner, losers=None) -> None:
    """警长当选：当选者自信；落选者不服（无 losers 不变；losers 含当选者自身跳过）。"""
    set_mood(g, winner, "自信", "当选警长", 1)
    for l in (losers or []):
        if l == winner:
            continue
        set_mood(g, l, "不服", f"{winner}号当选警长", 1)
