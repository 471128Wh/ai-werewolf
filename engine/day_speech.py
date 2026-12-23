# -*- coding: utf-8 -*-
"""发言层：五道闸（结构/预告/事实/科技词/账本）、软截断、遗言与白痴翻牌发言、发言定序、警徽流闸。自 engine.day 拆出（结构分层）；门面 day.py 转出全部名字，对局行为零变化。"""
import re
from collections import Counter
import config
from engine.types import Game, Player, by_id
from engine.state import alive, check_win
from engine import emotion, memory, ports, glog, schema, speech_rules, persona, learning, ledger, evidence, wolfplan, badgeflow
from engine import events as evt
from engine.parse import parse_seat, is_negated, negates, affirmed
from engine.records import Vote


def soft_truncate(text, cap=None):
    """句末软截断：只在句末截断，绝不切半句。"""
    cap = cap or config.SPEECH_SOFT_CAP
    if len(text) <= cap:
        return text
    cut = text[:cap]
    for i in range(len(cut) - 1, max(0, cap - 150), -1):
        if cut[i] in "。！？":
            return cut[:i + 1]
    return cut.rstrip() + "…"


def _last_words(g, comm, pid):
    p = by_id(g, pid)
    if p.human:
        txt = comm.human_speech("你出局了，请留遗言（只说没说完的事，不写复盘小作文）：") if comm else ""
    else:
        a = ports.ask_decide(g, p, "last_words", extra_task="你出局了，留遗言：只说没说完的事（身份判断与归票建议），不写复盘小作文。只回遗言正文。", temperature=0.8, max_tokens=config.MAX_TOKENS["last_words"])
        txt = str(a.get("content") or "")
    if txt:
        g["speeches"].append({"day": g["day"], "pid": pid, "text": txt, "tag": "遗言"})
    if comm:
        comm.ui_log(f"{pid}号遗言：{txt}", "ai")  # B-02 全文


def _idiot_speech(g, comm, p):
    """白痴翻牌发言（非死亡，120 秒）。"""
    if p.human:
        txt = comm.human_speech("你是白痴——翻牌发言（120 秒内）：") if comm else ""
    else:
        a = ports.ask_decide(g, p, "idiot_speech", extra_task="你是白痴，刚翻牌免死。发表翻牌发言（120 秒内）：可以亮明身份、给信息或归票。只回发言正文。", temperature=0.8, max_tokens=config.MAX_TOKENS["last_words"])
        txt = str(a.get("content") or "")
    if txt:
        g["speeches"].append({"day": g["day"], "pid": p.id, "text": txt, "tag": "翻牌发言"})
    if comm:
        comm.ui_log(f"{p.id}号（白痴翻牌发言）：{txt}", "ai")  # B-02


def _speech_order(g):
    ids = [p.id for p in alive(g)]
    if not ids:
        return []
    if g["sheriff"] is None or not any(d["day"] == g["day"] for d in g.deaths):
        return sorted(ids)
    anchor = min(d["pid"] for d in g.deaths if d["day"] == g["day"])
    n = len(g.players)  # B-64
    if g["speech_dir"] == "左":
        return sorted(ids, key=lambda x: (anchor - x) % n)
    return sorted(ids, key=lambda x: (x - anchor) % n)


def _rewrite_once(g, p, comm, task, check, orig=None):
    """改写一次：结果须过 check；B-02 改写体检——给了原文时，不足原文 1/3 且 <30 字视为偷懒，回退原文（返回 None）。"""
    a = ports.ask_decide(g, p, "speech_rewrite", extra_task=task)
    t2 = str(a.get("content") or "")
    if not t2 or check(t2):
        return None
    if orig and len(orig) >= 60 and len(t2) < max(30, len(orig) // 3):
        if comm:
            comm.ui_log(f"⚠️ 裁判核对：{p.id}号改写结果过短（{len(t2)}/{len(orig)} 字），保留原文", "sys")
        return None
    return t2


def _ledger_gate(g, p, txt, comm) -> str:
    """第⑤闸（C22-02/C22-03）：证据链无绑定→标猜测（记事件、人类可见提示）；AI 与既有声明自相矛盾→按一致性提醒重写一次。
    账本不可用→跳过校验并记日志（C22-02 降级）。输入：g/发言者/文本/comm；输出：文本；不抛。"""
    try:
        led = ledger.build(g)
    except Exception as e:  # noqa: BLE001 —— 账本缺失/损坏不阻塞发言：跳过校验并记日志
        glog.log_event(g, "ledger_unavailable", p.id, reason=str(e)[:60])
        return txt
    guess = evidence.check_fact(g, p.id, txt)
    if guess:
        glog.log_event(g, "guess", p.id, phase="speech", raw=txt[:60], reason="；".join(guess)[:60])
        if p.human and comm:
            comm.ui_log("⚠️ 裁判核对：" + "；".join(guess), "sys")
    if not p.human:
        if ledger.rewrite_needed(led, p.id, txt, g["day"]):
            note = ledger.consistency_prompt(led, p.id)
            t2 = _rewrite_once(g, p, comm, f"你的新发言与你此前的公开声明自相矛盾。{note}\n"
                                "重写这条发言，保持前后一致（狼可以撒谎，但不能自相矛盾），只回发言正文。",
                                lambda t: not ledger.rewrite_needed(led, p.id, t, g["day"]))
            if t2:
                return t2
        if comm:
            comm.ui_log(f"⚠️ 裁判核对：{p.id}号发言与其此前声明矛盾", "sys")
    else:
        note = ledger.contradiction_note(led, p.id, p.role)
        if note and comm:
            comm.ui_log(note, "sys")
    return txt


def _polish_speech(g, p, speech, comm):
    """发言五道闸：⓪ 三段式骨架与禁忌（D-05）→ ① 预告核查 → ② 事实核查 → ③ 输出层科技词守卫 → ④ 软截断 → ⑤ 账本/证据链（v22）。"""
    txt = speech.get("text") or ""
    viol = speech_rules.check_speech(txt)
    if viol:
        if p.human:
            for v in viol:
                if comm:
                    comm.ui_log(f"⚠️ 发言结构：{v}", "sys")
        else:
            t2 = _rewrite_once(g, p, comm, f"【发言结构未达标】{viol}。{speech_rules.rewrite_hint(viol)}", lambda t: not speech_rules.check_speech(t), orig=txt)  # B-02：改写体检
            if t2:
                txt = t2
            elif comm:
                comm.ui_log(f"⚠️ 裁判核对：{p.id}号发言结构未达标 {viol}", "sys")
    if memory.meta_preamble(txt):
        if p.human:
            txt = memory.strip_meta(txt)
        else:
            a = ports.ask_decide(g, p, "speech_rewrite", extra_task="你上一次发言以预告/元描述开头。规则：直接说出内容本身，删除一切预告。重写这条发言，只回发言正文。")
            t2 = str(a.get("content") or "")
            txt = t2 if t2 and not memory.meta_preamble(t2) else memory.strip_meta(txt)
    errs = memory.validate_speech_facts(g, p, txt)
    if errs:
        if p.human:
            for e in errs:
                if comm:
                    comm.ui_log(f"⚠️ 裁判核对：你的发言中'{e}'与公开记录不符", "sys")
        else:
            a = ports.ask_decide(g, p, "speech_rewrite", extra_task="【事实核查未通过】你的发言包含与公开记录不符的内容：\n"
                                + "\n".join(f"- {e}" for e in errs) + "\n请严格按发言摘要表重新发言，删除或更正这些引用。只回发言正文。")
            t2 = str(a.get("content") or "")
            if t2 and not memory.validate_speech_facts(g, p, t2):
                txt = t2
            else:
                for e in errs:
                    if comm:
                        comm.ui_log(f"⚠️ 裁判核对：{p.id}号发言中'{e}'与公开记录不符，请注意甄别", "sys")
    hits = persona.scan_tech(txt)
    if hits:
        if p.human:
            if comm:
                comm.ui_log(f"⚠️ 发言含科技词 {hits}，请改用生活化表达", "sys")
        else:
            t2 = _rewrite_once(g, p, comm, f"你的发言出现科技词 {hits}。你绝不体现任何 AI 或科技属性——重写这条发言，去掉这些词，只回发言正文。", lambda t: not persona.scan_tech(t), orig=txt)  # B-02：改写体检
            if t2:
                txt = t2
            elif comm:
                comm.ui_log(f"⚠️ 裁判核对：{p.id}号发言含科技词 {hits}", "sys")
    txt = _ledger_gate(g, p, txt, comm)  # 第⑤闸（v22）
    speech["text"] = soft_truncate(txt)
    return speech


def _maybe_badge_flow(g: Game, comm, p: Player, txt: str) -> None:
    """Z-39＋Z-16＋Z-17（C-01 接线）：预言家肯定跳身份（parse.affirmed——'我不是预言家'不触发）时 100% 给警徽流；
    每人只给一次；文本过 _polish_speech 四闸；目标与硬规则在 badgeflow（D22-04）。输入：g/comm/发言者/发言文本；输出：None；不抛。"""
    if p.role != "预言家" or not affirmed(txt, "预言家"):
        return
    if any(s["pid"] == p.id and s.get("tag") == "警徽流" for s in g["speeches"]):
        return
    has_kill = any(e.get("kind") == "验" and e.get("actor") == p.id and e.get("result") == "狼人" for e in g["night_log"])
    flow = badgeflow.badge_flow(g, comm, p, "查杀" if has_kill else "金水")
    if not flow:
        return
    flow = _polish_speech(g, p, {"text": flow}, comm)["text"]
    if not flow:
        return
    g["speeches"].append({"day": g["day"], "pid": p.id, "text": flow, "tag": "警徽流"})
    evt.emit(g, "speech", p.id, tag="警徽流")
    if comm:
        comm.ui_log(f"{p.id}号（警徽流）：{flow}", "ai")
