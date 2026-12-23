# -*- coding: utf-8 -*-
"""放逐层：骑士决斗、自爆、票层/计票/收集票/理由核查、PK 发言、投票放逐轮与收尾。自 engine.day 拆出。"""
import re
from collections import Counter
import config
from engine.types import Game, Player, by_id
from engine.state import alive, check_win
from engine import emotion, memory, ports, glog, schema, speech_rules, persona, learning, ledger, evidence, wolfplan, badgeflow
from engine import events as evt
from engine.parse import parse_seat, is_negated, negates, affirmed
from engine.records import Vote
from engine.day_speech import _idiot_speech


EVIDENCE = re.compile(r"(查杀|金水|报验|发言矛盾|票型|逻辑|视角|信息)")


GRUDGE_PHRASES = re.compile(r"(旧怨|上局|上次|上一局)[^，。]*")


def _try_duel(g, comm, p) -> bool:
    """骑士决斗（全场一次）：决斗到狼→其立即出局、白天结束入夜；决斗到好人→骑士以死谢罪、白天继续。
    Z-61（v22 新立项）：原"决斗好人"分支为不可达段，覆盖批删除后误作"白天结束且骑士不死"——按规则卡修复。"""
    if p.role != "骑士" or g["duel_used"]:
        return False
    cands = [q.id for q in alive(g) if q.id != p.id]
    if not cands:
        return False
    if p.human:
        raw = comm.human_speech(f"骑士：是否发动决斗？回 决斗X号 或 不决斗（候选{cands}）") if comm else ""
    else:
        a = ports.ask_decide(g, p, "duel", extra_task=f"你是骑士，是否翻牌决斗一人（全场一次；决斗狼人→其立即出局并进入黑夜，决斗好人→你以死谢罪且白天继续）？候选{cands}。只回：决斗X号 或 不决斗。", temperature=0.3, max_tokens=20)
        raw = str(a.get("content") or "")
    m = re.search(r"决斗\s*(\d+)\s*号", raw)
    if not m or is_negated(raw, "决斗") or negates(raw, "决斗"):
        return False
    if int(m.group(1)) not in cands:
        return False
    t = int(m.group(1))
    g["duel_used"] = True
    target = by_id(g, t)
    if comm:
        comm.ui_log(f"⚔️ 骑士{p.id}号翻牌，决斗{t}号！", "evt")
    from engine import settle, badge
    if target.role in config.WOLF_ROLE_NAMES:
        settle.settle_chain(g, comm, [{"pid": t, "cause": "决斗", "lw": False, "actor": p.id}], scene="exile")
        if check_win(g):
            g["day_ended"] = True
            return True
        badge.badge_sweep(g, comm)
        g["day_ended"] = True  # 决斗成功：立即入夜
        return True
    settle.settle_chain(g, comm, [{"pid": p.id, "cause": "决斗", "lw" : False, "actor": t}], scene="exile")  # Z-61：骑士以死谢罪
    if check_win(g):
        g["day_ended"] = True
        return True
    badge.badge_sweep(g, comm)
    if comm:
        comm.ui_log(f"{t}号是好人——骑士{p.id}号以死谢罪，白天继续", "evt")
    return False


def _try_detonate(g: Game, comm, p: Player) -> bool:
    if p.role not in config.DETONATE_ROLES:
        return False
    if p.human:
        raw = comm.human_speech("狼人：是否自爆？回 自爆（白狼王可回 自爆带X号）或 不自爆：") if comm else ""
    else:
        a = ports.ask_decide(g, p, "detonate", extra_task="你是狼人，可以选择自爆。只回：自爆、白狼王带X号、或不自爆。", temperature=0.5, max_tokens=20)
        raw = str(a.get("content") or "")
    if is_negated(raw, "自爆") or "自爆" not in raw:
        return False
    take = None
    if p.role == "白狼王":
        m = re.search(r"带(?:走)?\s*(\d+)\s*号", raw)
        if m and not negates(raw, "带"):
            try:
                t = int(m.group(1))
                if t != p.id and by_id(g, t).alive:
                    take = t
            except KeyError:
                take = None
    _detonate(g, comm, p, take)
    return True


def _detonate(g: Game, comm, p: Player, take_target: int | None = None) -> None:
    from engine import settle, badge
    g["detonations_total"] += 1
    evt.emit(g, "detonate", p.id, take=take_target)  # S22-03
    if comm:
        comm.ui_log(f"💥 {p.id}号自爆！身份是：{p.role}", "evt")
    events = [{"pid": p.id, "cause": "自爆", "lw": False}]
    if p.role == "白狼王" and take_target and take_target != p.id:  # G-3（金丝雀锚点）
        if by_id(g, take_target).alive:
            events.append({"pid": take_target, "cause": "白狼王带走", "lw": False, "actor": p.id})
    settle.settle_chain(g, comm, events, scene="exile")
    if check_win(g):
        g["day_ended"] = True
        return
    if not settle.is_last_wolf(g, p.id) and p.role != "白狼王":
        if p.human:
            txt = comm.human_speech("你自爆了，30秒指刀遗言：") if comm else ""
        else:
            a = ports.ask_speech(g, p, "遗言")
            txt = str((a or {}).get("text") or "")
        if txt:
            g["speeches"].append({"day": g["day"], "pid": p.id, "text": txt, "tag": "遗言"})
            if comm:
                comm.ui_log(f"{p.id}号自爆遗言：{txt}", "ai")  # B-02
    badge.badge_sweep(g, comm)
    if g["election_state"] == "pending":  # N-9（金丝雀锚点）
        g["election_state"] = "interrupted"
        evt.emit(g, "election", None, to="interrupted")
        if comm:
            comm.ui_log("竞选中断：警徽保留，白天结束", "sys")
    elif g["election_state"] == "interrupted":
        g["election_state"] = "cancelled"
        g["sheriff_election_done"] = True
        evt.emit(g, "election", None, to="cancelled")
        if comm:
            comm.ui_log("竞选取消：警徽流失，本局无警长，白天结束", "sys")
    g["day_ended"] = True


def _tally(g, ballots):
    weights = {}
    for vid, tgt in ballots.items():
        w = config.SHERIFF_WEIGHT if vid == g["sheriff"] else 1.0
        weights[tgt] = weights.get(tgt, 0) + w
    return weights


def _vote_layer(g, v, cands) -> tuple:
    """D-04 投票策略分层。输入：g/投票者/候选；输出：(标签, 提示片段)；不抛。
    归票：警长归票在场且候选内；冲票：自己的发言归票与警长归票冲突（坚持己见）；保票：被归票者本人（Z-04：原第三分支恒近真，改被归票者恒保票）。"""
    call = g.get("sheriff_call")
    intent = g["vote_intent"].get(v.id)
    if call and call in cands and call != v.id and (intent is None or intent == call):
        return "归票", f"策略：归票——警长已归票{call}号，跟票是默认选择。"
    if call and intent and intent != call and intent in cands:
        return "冲票", f"策略：冲票——你发言归票{intent}号与警长归票{call}号冲突，坚持己见要有新证据。"
    if call and call in cands:
        return "保票", ("策略：保票——你被归票，准备自证或反驳（可投自己）。" if call == v.id else f"策略：保票——{call}号被归票，若你判断他是好人（或需保护），给理由并投他处。")
    return "自由", ""


def _collect_ballots(g, comm, tied) -> dict:
    ballots = {}
    for v in alive(g):
        if tied and v.id in tied:
            continue
        if v.role == "白痴" and v.flags.get("flipped"):
            continue
        cands = list(tied) if tied else [q.id for q in alive(g) if q.id != v.id]
        if v.human:
            raw = ""
            hint = f"（警长归票{g['sheriff_call']}号）" if g.get("sheriff_call") else ""
            for _ in range(3):
                raw = comm.human_speech(f"投票放逐：投谁？候选{cands}{hint}（格式：X号|理由，或回'弃票'）") if comm else ""
                if raw.strip() in ("弃票", "弃") or re.match(r"\s*(\d+)\s*号?\s*[|｜]\s*(.+)", raw):
                    break
            if raw.strip() in ("弃票", "弃"):
                continue
        else:
            layer, layer_hint = _vote_layer(g, v, cands)  # D-04
            g.setdefault("eval_meta", {}).setdefault("vote_layers", {})[v.id] = layer
            hint = ("警长已归票" + str(g["sheriff_call"]) + "号，好人无查杀级反证必须跟票。" if g.get("sheriff_call") else "")
            d01 = ("用药博弈：女巫局里狼可能诈药——投票理由里可点出'自称女巫却不用药'的矛盾。" if "女巫" in g["board"] else "")
            ww = learning.vote_weights(g, v)  # D22-01：对手判读→投票权重（提示层，不进计票）
            g.setdefault("eval_meta", {}).setdefault("vote_weights", {})[v.id] = ww
            hot = sorted(ww.items(), key=lambda kv: -kv[1])[:2]
            w_hint = ("判读权重（仅提示，不作证据）：" + "、".join(f"{x}号{w:.2f}" for x, w in hot) + "。") if hot else ""
            cb: dict = {}
            for t in cands[:6]:  # D22-11：好人侧反做局——怀疑某人若只利好 X，对 X 加疑
                cb.update(wolfplan.cui_bono(g, v, t))
            cb_hint = ("反做局提示：若你怀疑某人只利好" + "、".join(f"{x}号" for x in sorted(cb)) + "，对受益者加疑。") if cb else ""
            a = ports.ask_decide(g, v, "vote", extra_task=(f"投票放逐一名玩家，候选{cands}。输出'X号|理由'，理由必须基于本局证据（查杀/金水/票型/发言矛盾）。{hint}{layer_hint}{d01}{w_hint}{cb_hint}"), temperature=0.3, max_tokens=100)
            raw = str(a.get("content") or "")
        m = re.match(r"\s*(\d+)\s*号?\s*[|｜]\s*(.+)", raw or "")
        if not m or int(m.group(1)) not in cands:
            em = g.setdefault("eval_meta", {})  # Z-22：无效输入计违规——人类三次无效不再静默丢票
            em["vote_violations"] = em.get("vote_violations", 0) + 1
            if v.human and comm:
                comm.ui_log("⚠️ 投票输入无效，本轮按弃票处理并记违规一次", "sys")
            continue
        tgt = int(m.group(1))
        intent = g["vote_intent"].get(v.id)
        if intent and intent in cands and intent != tgt:  # 金丝雀锚点
            if comm:
                comm.ui_log(f" （{v.id}号发言归票{intent}号但投票{tgt}号，已按发言归票纠正）", "sys")
            tgt = intent
        if not _check_vote_reason(g, v, m.group(2), comm):
            continue
        ballots[v.id] = tgt
        glog.log_decision(g, "vote", v.id, basis=m.group(2), raw=raw, parsed=tgt, state=glog.snapshot_state(g, v))
    return ballots


def _tally_and_record(g, comm, ballots, attempt) -> list:
    weights = _tally(g, ballots)
    top_w = max(weights.values())
    leaders = sorted(t for t, w in weights.items() if w == top_w)
    emotion.on_vote_result(g, weights, leaders[0] if len(leaders) == 1 else None)
    kind = "放逐PK" if attempt else "放逐"
    g.votes.append(Vote(day=g["day"], kind=kind, ballots=dict(ballots), tally="、".join(f"{t}号" for t in leaders), call=g.get("sheriff_call"), caller=g.get("sheriff"), round=attempt))
    evt.emit(g, "vote", None, kind=kind, tally="、".join(f"{t}号" for t in leaders), round=attempt)  # S22-03
    return leaders


def _pk_speeches(g, comm, tied) -> None:
    for pid in tied:
        p = by_id(g, pid)
        if p.human:
            txt = comm.human_speech("放逐平票 PK 发言（90字内）：") if comm else ""
        else:
            a = ports.ask_speech(g, p, "PK")
            txt = str((a or {}).get("text") or "")
        g["speeches"].append({"day": g["day"], "pid": pid, "text": txt[:90], "tag": "PK"})
        evt.emit(g, "speech", pid, tag="PK")
        if comm:
            comm.ui_log(f"{pid}号PK：{txt[:90]}", "ai")


def _vote_round(g: Game, comm) -> Player | None:
    if comm:
        comm.ui_log(speech_rules.judge_line("vote"), "judge")
    tied = None
    for attempt in range(2):  # Z-21（重验通过）：平票→PK 发言→重投——块在循环层
        ballots = _collect_ballots(g, comm, tied)
        if not ballots:
            return None
        leaders = _tally_and_record(g, comm, ballots, attempt)
        if len(leaders) == 1:
            if comm:
                comm.ui_log(speech_rules.judge_line("exile"), "judge")
            return _finish_exile(g, comm, leaders[0], ballots)
        if attempt == 0:
            tied = leaders
            _pk_speeches(g, comm, tied)
            if comm:
                comm.ui_log(f"放逐平票：{'、'.join(f'{t}号' for t in tied)}进入 PK", "evt")
                comm.ui_log(speech_rules.judge_line("pk"), "judge")
    return None


def _finish_exile(g: Game, comm, top: int, ballots: dict) -> Player:
    from engine import settle, badge
    exiled = by_id(g, top)
    if comm:
        comm.ui_log(f"{top}号被放逐", "evt")
    if exiled.role == "白痴" and not exiled.flags.get("flipped"):
        exiled.flags["flipped"] = True
        if comm:
            comm.ui_log(f"🤡 {top}号是白痴——翻牌免死！失去投票权", "evt")
        _idiot_speech(g, comm, exiled)  # N-8（金丝雀锚点）
        badge.badge_flip(g, comm, exiled)
        emotion.on_exile(g, exiled, list(ballots.keys()))
        return exiled
    settle.settle_chain(g, comm, [{"pid": top, "cause": "放逐", "lw": True}], scene="exile")
    emotion.on_exile(g, exiled, list(ballots.keys()))
    badge.badge_sweep(g, comm)
    return exiled


def _check_vote_reason(g: Game, voter: Player, intent: str, comm=None) -> bool:
    cleaned = GRUDGE_PHRASES.sub("", intent)  # 金丝雀锚点
    if EVIDENCE.search(cleaned):
        return True
    if voter.human:
        raw2 = ""  # Z-14：comm=None 时不再 NameError
        if comm:
            raw2 = comm.human_speech(f"你的投票理由'{intent}'缺少本局证据（查杀/金水/票型/发言矛盾）。请补充理由：")
        if EVIDENCE.search(GRUDGE_PHRASES.sub("", raw2 or "")):
            return True
        em = g.setdefault("eval_meta", {})
        em["vote_violations"] = em.get("vote_violations", 0) + 1
        if comm:
            comm.ui_log("⚠️ 投票理由无本局证据，记违规一次（票仍计入）", "sys")
        return True
    a = ports.ask_decide(g, voter, "vote_reason", extra_task=(f"你的投票理由'{intent}'没有本局证据。请基于查杀/金水/票型/发言矛盾重新给出理由，只回理由。"), temperature=0.3, max_tokens=60)
    again = GRUDGE_PHRASES.sub("", str(a.get("content") or ""))
    if EVIDENCE.search(again):
        return True
    em = g.setdefault("eval_meta", {})
    em["vote_violations"] = em.get("vote_violations", 0) + 1
    return False
