# -*- coding: utf-8 -*-
"""白天流程。顺序（封板 R3）：公布死讯 → 技能链→遗言(settle) → 警徽决策 → 竞选 → 发言定序 → 发言 → 警长归票 → 投票(PK)。
v21.0 snap-004 层 4（D-04 投票策略分层／B-02 全文显示／D-01 博弈提示）：
- D-04：_vote_layer(g, v, cands) -> ("归票"/"冲票"/"保票", hint)——警长归票在场且候选内→归票；vote_intent 与归票冲突→冲票；
  被攻击/狼队友被投→保票；标签进 AI 提示、写 eval_meta.vote_layers[pid]（三种行为可区分）
- B-02：发言/PK/警上/遗言 ui_log 去 [:60]/[:80] 截断——全文显示
- D-01：投票提示附带用药博弈提醒（女巫局：狼可能诈药）
v22.0-snap-007（阶段 6）：
- Z-14：_check_vote_reason 人类分支 raw2 初始化（comm=None 不再 NameError）
- Z-39＋Z-16＋Z-17：警徽流接线——预言家肯定跳身份（parse.affirmed，否定句不触发）100% 给警徽流，文本过 _polish_speech 四闸
- Z-21（重验通过）：放逐平票→PK 发言→重投（块在 for 循环层）
- Z-22：人类三次无效投票输入→计违规＋告知（不静默丢票）；警长票同口径
- Z-61（新立项·〇-3#7 重验发现）：_try_duel 决斗到好人——骑士以死谢罪白天继续（原为不可达段，覆盖批删除后行为与规则卡相反）
- D22-01：learning.vote_weights 接入投票提示（提示层，不进计票）＋写 eval_meta.vote_weights
- D22-11：好人侧 cui bono（wolfplan.cui_bono）进投票提示
- C22-02/C22-03：_polish_speech 第⑤闸——证据链无绑定标猜测（记事件降权）；AI 与既有声明自相矛盾按一致性提醒重写一次
- S22-03：speech/vote/election/detonate 经 events.emit（模块别名 evt——本文件 _detonate 局部变量名 events 为既有写点）
- Z-04：_vote_layer 归票分支排除被归票者本人；保票＝被归票者恒保票（原第三分支恒近真）
金丝雀锚点（6 处，逐字不动）。"""
import re
from collections import Counter
import config
from engine.types import Game, Player, by_id
from engine.state import alive, check_win
from engine import emotion, memory, ports, glog, schema, speech_rules, persona, learning, ledger, evidence, wolfplan, badgeflow
from engine import events as evt
from engine.parse import parse_seat, is_negated, negates, affirmed
from engine.records import Vote
EVIDENCE = re.compile(r"(查杀|金水|报验|发言矛盾|票型|逻辑|视角|信息)")
GRUDGE_PHRASES = re.compile(r"(旧怨|上局|上次|上一局)[^，。]*")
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
def run_day(g, comm):
    g["phase"] = "白天"
    g["day_ended"] = False
    g["sheriff_call"] = None
    n = g["day"]
    if comm:
        comm.ui_log(f"── 第 {n} 天 ──", "sys")
    todays = [d for d in g.deaths if d["day"] == n]
    if comm:
        if todays:
            for d in todays:
                comm.ui_log(f"天亮了，{d['pid']}号倒牌", "evt")
        else:
            comm.ui_log("天亮了，昨夜平安夜", "evt")
        comm.ui_log(speech_rules.judge_line("day_start"), "judge")
    from engine import settle, badge
    settle.settle_chain(g, comm, g["pending_deaths"], scene="dawn")
    g["pending_deaths"] = []
    if check_win(g):
        return
    badge.badge_sweep(g, comm)
    if not g["sheriff_election_done"]:
        _sheriff_election(g, comm)
    if check_win(g) or g["day_ended"]:
        return
    if g["sheriff"] is not None and by_id(g, g["sheriff"]).alive and todays:
        sher = by_id(g, g["sheriff"])
        if sher.human:
            raw = comm.human_speech("警长：今天发言方向？回 左 或 右：") if comm else "右"
            g["speech_dir"] = "左" if "左" in raw else "右"
        else:
            a = ports.ask_decide(g, sher, "speech_dir", extra_task="你是警长：选择今天发言方向（左=死者小号方向 / 右=大号方向）。只回：左 或 右。", temperature=0.3, max_tokens=5)
            g["speech_dir"] = "左" if "左" in str(a.get("content") or "") else "右"
    _speech_round(g, comm)
    if check_win(g) or g["day_ended"]:
        return
    _vote_round(g, comm)
    if check_win(g):
        return
    badge.badge_sweep(g, comm)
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
def _speech_round(g, comm):
    order = _speech_order(g)
    prev = prev2 = None
    for pid in order:
        if g["day_ended"] or check_win(g):
            return
        p = by_id(g, pid)
        if not p.alive:
            continue
        if _try_duel(g, comm, p):
            return
        if g["day_ended"]:
            return
        if p.role in config.DETONATE_ROLES and _try_detonate(g, comm, p):
            return
        if p.human:
            txt = comm.human_speech("轮到你发言：") if comm else ""
            speech = {"text": txt}
        else:
            speech = ports.ask_speech(g, p, "发言", prev=prev, prev2=prev2)
        raw_text = speech.get("text") or ""
        speech = _polish_speech(g, p, speech, comm)
        txt = speech.get("text", "")
        if not txt:
            continue
        g["speeches"].append({"day": g["day"], "pid": p.id, "text": txt, "tag": "发言"})
        ports.tag_emotion(g, p.id, speech.get("emotion"))
        er = speech.get("read")
        if er:
            ports.store_read(g, p, er)
        glog.log_decision(g, "speech", p.id, basis="发言", raw=raw_text, parsed=txt[:120], state=glog.snapshot_state(g, p))
        emotion.on_speech_attacks(g, p.id, txt)
        evt.emit(g, "speech", p.id)
        _maybe_badge_flow(g, comm, p, txt)  # Z-39：肯定跳身份→警徽流（过四闸）
        prev2, prev = prev, txt
        if comm:
            comm.ui_log(f"{p.id}号：{txt}", "ai")  # B-02 全文
    _sheriff_call(g, comm)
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
