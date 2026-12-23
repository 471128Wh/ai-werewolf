# -*- coding: utf-8 -*-
"""警长选举层：上警、退水、选举/PK 投票与发言、归票。自 engine.day 拆出。"""
import re
from collections import Counter
import config
from engine.types import Game, Player, by_id
from engine.state import alive, check_win
from engine import emotion, memory, ports, glog, schema, speech_rules, persona, learning, ledger, evidence, wolfplan, badgeflow
from engine import events as evt
from engine.parse import parse_seat, is_negated, negates, affirmed
from engine.records import Vote
from engine.day_speech import _polish_speech
from engine.exile import _try_detonate


def _sheriff_call(g, comm) -> None:
    g["sheriff_call"] = None
    s = g["sheriff"]
    if s is None:
        return
    sher = by_id(g, s)
    if not sher.alive:
        return
    cands = [q.id for q in alive(g) if q.id != s]
    if sher.human:
        raw = ""
        for _ in range(3):
            raw = comm.human_speech(f"警长归票：号召全场放逐谁？候选{cands}（0=不归票）") if comm else ""
            if raw.strip() == "0" or parse_seat(raw) in cands:
                break
    else:
        a = ports.ask_decide(g, sher, "sheriff_call", extra_task=f"你是警长，发表归票发言：号召全场放逐谁？候选{cands}，0=不归票。归票优先级：查杀位>多源行为锁定的狼>当前最可疑位。只回座位号或0。", temperature=0.3, max_tokens=20)
        raw = str(a.get("content") or "")
    t = parse_seat(raw) or 0
    g["sheriff_call"] = t if t in cands else None
    if g["sheriff_call"] and comm:
        comm.ui_log(f"👑 警长归票：{g['sheriff_call']}号", "evt")


# ── 警长竞选 ──
def _election_resume(g: Game, comm) -> list | None:
    runners = [pid for pid in g["election_runners"] if by_id(g, pid).alive]
    if not runners:
        g["sheriff_election_done"] = True
        g["election_state"] = "done"
        evt.emit(g, "election", None, to="done")
        if comm:
            comm.ui_log("候选人归零：警徽流失，本局无警长", "sys")
        return None
    for pid in runners:
        p = by_id(g, pid)
        if p.role in config.DETONATE_ROLES and _try_detonate(g, comm, p):
            return None
    return runners


def _election_runup(g: Game, comm) -> list:
    runners = []
    for p in alive(g):
        if p.role in ("预言家", "通灵师"):
            run = True  # T0（金丝雀锚点）
        elif p.human:
            raw = ""
            for _ in range(3):
                raw = comm.human_speech("是否上警？回：上 或 不上：") if comm else ""
                if raw.strip().startswith(("上", "不")):
                    break
            run = ("上" in raw) and not is_negated(raw, "上")
        else:
            a = ports.ask_decide(g, p, "election", extra_task="是否上警？只回：上 或 不上", temperature=0.3, max_tokens=10)
            raw = str(a.get("content") or "")
            run = ("上" in raw) and not is_negated(raw, "上")
        if run:
            runners.append(p.id)
    g["election_runners"] = list(runners)
    for pid in runners:
        g["ever_ran_for_sheriff"][pid] = True
    g.votes.append(Vote(day=g["day"], kind="上警", runners=list(runners)))
    return runners


def _election_speeches(g: Game, comm, runners: list) -> bool:
    for pid in runners:
        if g["day_ended"]:
            return False
        p = by_id(g, pid)
        if p.role in config.DETONATE_ROLES and _try_detonate(g, comm, p):
            return False
        if p.human:
            txt = comm.human_speech("警上发言（100字内）：") if comm else ""
            speech = {"text": txt}
        else:
            speech = ports.ask_speech(g, p, "警上发言")
        speech = _polish_speech(g, p, speech, comm)
        txt = str(speech.get("text") or "")[:100]
        g["speeches"].append({"day": g["day"], "pid": pid, "text": txt, "tag": "警上发言"})
        ports.tag_emotion(g, pid, speech.get("emotion"))
        evt.emit(g, "speech", pid, tag="警上发言")
        if comm:
            comm.ui_log(f"{pid}号（警上）：{txt}", "ai")  # B-02（警上发言存储上限 100 保留）
    return True


def _election_withdraw(g: Game, comm, runners: list) -> list:
    stay = []
    for pid in runners:
        p = by_id(g, pid)
        if p.role in ("预言家", "通灵师"):
            stay.append(pid)
            continue
        if p.human:
            raw = ""
            for _ in range(3):
                raw = comm.human_speech("是否退水？回：退 或 留：") if comm else ""
                if raw.strip().startswith(("退", "留")):
                    break
            withdraw = ("退" in raw) and not is_negated(raw, "退")
        else:
            a = ports.ask_decide(g, p, "withdraw", extra_task="是否退水？只回：退 或 留", temperature=0.3, max_tokens=10)
            raw = str(a.get("content") or "")
            withdraw = ("退" in raw) and not is_negated(raw, "退")
        if not withdraw:
            stay.append(pid)
    return stay


def _election_ballots(g: Game, comm, voters: list, stay: list) -> dict:
    ballots = {}
    for vid in voters:
        v = by_id(g, vid)
        if v.role == "白痴" and v.flags.get("flipped"):
            continue
        if v.human:
            raw = ""
            for _ in range(3):
                raw = comm.human_speech(f"警长选举：投谁？候选{stay}（格式：X号|理由）") if comm else ""
                if re.match(r"\s*(\d+)\s*号?\s*[|｜]\s*(.+)", raw or ""):
                    break
        else:
            a = ports.ask_decide(g, v, "sheriff_vote", extra_task=f"警长选举：投谁？候选{stay}，格式：X号|理由", temperature=0.5, max_tokens=30)
            raw = str(a.get("content") or "")
        m = re.match(r"\s*(\d+)\s*号?\s*[|｜]\s*(.+)", raw or "")
        if m and int(m.group(1)) in stay:
            ballots[vid] = int(m.group(1))
        else:
            schema.reject(g, "sheriff_vote", vid, raw, "格式不合法或目标不在候选")
            if v.human:  # Z-22：人类三次无效输入计违规（不静默）
                em = g.setdefault("eval_meta", {})
                em["vote_violations"] = em.get("vote_violations", 0) + 1
                if comm:
                    comm.ui_log("⚠️ 警长投票输入无效，本轮弃票并记违规一次", "sys")
    return ballots


def _can_vote_sheriff(g: Game, pid: int, stage: str) -> bool:
    if stage == "first":
        return not g["ever_ran_for_sheriff"].get(pid, False)
    if stage == "pk":
        return pid not in g["pk_candidates"]
    raise ValueError(f"未知的投票阶段 {stage!r}")


def _election_pk_speeches(g: Game, comm, leaders: list) -> None:
    for pid in leaders:
        p = by_id(g, pid)
        if p.human:
            txt = comm.human_speech("警长 PK 发言（90字内）：") if comm else ""
        else:
            a = ports.ask_speech(g, p, "PK")
            txt = str((a or {}).get("text") or "")
        g["speeches"].append({"day": g["day"], "pid": pid, "text": txt[:90], "tag": "警长PK"})
        evt.emit(g, "speech", pid, tag="警长PK")
        if comm:
            comm.ui_log(f"{pid}号警长PK：{txt[:90]}", "ai")


def _election_vote(g: Game, comm, runners: list, stay: list) -> None:
    for attempt in range(2):
        stage = "first" if attempt == 0 else "pk"
        voters = [q.id for q in alive(g) if _can_vote_sheriff(g, q.id, stage)]
        ballots = _election_ballots(g, comm, voters, stay)
        if not ballots:
            break
        cnt = Counter(ballots.values())
        top = max(cnt.values())
        leaders = sorted(t for t, c in cnt.items() if c == top)
        kind = "警长" if attempt == 0 else "警长PK"
        g.votes.append(Vote(day=g["day"], kind=kind, ballots=dict(ballots), tally="、".join(f"{t}号" for t in leaders), round=attempt))
        evt.emit(g, "vote", None, kind=kind, round=attempt)  # S22-03
        if len(leaders) == 1:
            g["sheriff"] = leaders[0]
            emotion.on_sheriff_elected(g, leaders[0], [q for q in stay if q != leaders[0]])
            evt.emit(g, "election", leaders[0], to="done")
            if comm:
                comm.ui_log(f"🏆 {leaders[0]}号当选警长（1.5票权）", "evt")
            break
        g["pk_candidates"] = list(leaders)
        _election_pk_speeches(g, comm, leaders)
        if comm:
            comm.ui_log(speech_rules.judge_line("pk"), "judge")
        stay = leaders
    g["sheriff_election_done"] = True
    g["election_state"] = "done"


def _sheriff_election(g: Game, comm) -> None:
    resume = (g["election_state"] == "interrupted")
    if resume:
        runners = _election_resume(g, comm)
        if runners is None:
            return
    else:
        runners = _election_runup(g, comm)
    if not runners:
        g["sheriff_election_done"] = True
        g["election_state"] = "done"
        evt.emit(g, "election", None, to="done")
        if comm:
            comm.ui_log("无人上警，本局无警长", "sys")
        return
    if not resume and not _election_speeches(g, comm, runners):  # B-91
        return
    stay = _election_withdraw(g, comm, runners)
    if len(stay) == 1:
        g["sheriff"] = stay[0]
        g["sheriff_election_done"] = True
        g["election_state"] = "done"
        emotion.on_sheriff_elected(g, stay[0], [q for q in runners if q != stay[0]])
        g.votes.append(Vote(day=g["day"], kind="警长", ballots={}, tally=f"{stay[0]}号唯一上警"))
        evt.emit(g, "election", stay[0], to="done")
        if comm:
            comm.ui_log(f"🏆 {stay[0]}号当选警长（唯一上警，1.5票权）", "evt")
        return
    _election_vote(g, comm, runners, stay)
