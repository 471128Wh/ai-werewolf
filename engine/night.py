# -*- coding: utf-8 -*-
"""夜间流程：按板子 night_order 驱动（封板 v2.5：板 1–5/7/8 预言家先于女巫；板 6 例外）。
机械狼/石像鬼互不知晓：不参与狼队频道与刀协商；女巫全程不可自救（P1-8）；同守同救则死。
v1.2 变更：
- A-02（G-10/Q-1）：删除 feared 死分支（守墓人/石像鬼/摄梦人/通灵师/机械狼与梦魇永不同板）
- C-02（F-13）：女巫被恐惧当夜仍知刀口（封板读法 A）——写 night_log"刀口告知"
- C-03（F-07）：强制行动解析失败重问一次，不再静默跳过
- C-01：座位号解析统一走 engine.parse.parse_seat
- V-03：无条件 ui_log 泄私门控
- D-08：人类知情狼可见本夜黑板摘要（对局中实时）
night_log 契约：刀/验/毒/守/救/学习/恐惧/摄梦/追刀/石像鬼查/通灵/学习验/守墓/刀口告知。
v21.0（P 组对齐返工）：P-02 否定统一；A-07 三函数拆分；A-02 Death 数据类。
v21.0 收口批（三-A）：1d-04 女巫拆四函数；1d-05 _agrees helper；1d-07 动词感知否定。
v21.0 snap-004 层 3–4：
- E-01#3：_pick_target 解析失败写入 eval_meta.invalid_targets[pid]（每失败一次计 1）
- G-03：刀口决策快照 kind="knife"（raw＝夜聊原文汇总、basis＝夜聊协商＋数据库画像）
- C-01 夜聊多轮自由对话（替代表单式分工）：≥3 轮，每轮每只 AI 狼就"刀谁/为什么/反驳谁"发言，
  发言带前文引用与刀口依据（E-02 database.basis_for 画像行），记录进 g["wolf_channel"]；人类知情狼全程可见（R-21-7）
- B-02：黑板与夜聊全文显示（去 50 字截断）
- D-05：夜聊发言经 speech_rules.check_speech 骨架校验（缺段/禁忌→记事件不重写）
v21.0 snap-004 包 16（收口）：_seer_action 改经 _pick_target(retries=2)；同修人类路径去缩进两处。
v22.0-snap-007（阶段 3）：
- 源文缺陷修复：_night_talk 末尾 viol 校验缩进移入 for w——每只狼的夜聊都经 check_speech（原只校验每轮最后一只狼）
- D22-10 狼队多槽计划：策略/悍跳位改由 wolfplan.pick_strategy／pick_jumper 计算（替换 state 的 rng.choice，随机策略＝0；state 初值作回退）；
  计划槽（knife/fear/jumper/strategy/frame/fake_gold）经 wolfplan.apply 写 g["wolf_plan"]（黑板渲染沿用 private._wolf_plan）
- D22-11 做局：frame{target,logic,via} 由 wolfplan.frame 计算；好人侧 cui_bono 在 wolfplan（day 侧消费第13包）
- X22-04 夜聊闲聊轮（T2-4 社交化）：CHAT_ROUNDS=1 非刀口话题；前文引用 PREV_KEEP×PREV_CHARS＝10×200 字；
  反应型人设（aggression≥REACTIVE_MIN）须引用前一位发言；黑板窗口按本夜全部轮次显示（R-21-7 全文）
- S22-03 事件接线：刀口/恐惧经 events.emit（kind knife/fear）；死亡事件由 settle 发（双轨不重复）
- E22-01（梦魇可恐范围 G-10）：条件项——待 Z-25 口径统一后销项，本包默认不做
金丝雀锚点（9 处，逐字不动）：actors 行／if not actors:／解药行前缀 if save_ok and knife and knife != witch.id and／
if guarded and saved:／if g["dreamer"] == tgt:／if cause == "双刀":／elif g["mech_guard_target"] == pt:／
"狼人" if ... else "好人"／camp = "狼人" if ... else "好人"。"""
import re
from collections import Counter
import config
from engine.types import by_id
from engine.state import alive
from engine import emotion, ports, glog, schema, speech_rules, database, wolfplan, events
from engine.parse import parse_seat, negates, is_negated
from engine.records import Death

NIGHT_HANDLERS = {}
TALK_ROUNDS = 3  # C-01：夜聊至少 3 轮
CHAT_ROUNDS = 1  # X22-04：每夜 ≥1 轮非刀口闲聊
PREV_KEEP, PREV_CHARS = 10, 200  # X22-04：前文引用 10×200 字
REACTIVE_MIN = 0.6  # X22-04：反应型人设阈值（aggression）
CHAT_TEMPLATE = "狼队闲聊 第{r}/{n} 轮（非刀口话题）：聊一句白天的表现、谁像神、或你自己的日常；不谈刀口。"


def run_night(g, comm):
    g["day"] += 1
    g["phase"] = "夜"
    n = g["day"]
    if not g["first_night_done"]:
        _notify_roles(g, comm)
        g["first_night_done"] = True
    if comm:
        comm.ui_log(f"── 第 {n} 夜 ──", "sys")
        comm.ui_log(speech_rules.judge_line("night_start"), "judge")  # D-05 法官台词
    emotion.decay(g)
    # 转存"昨晚"状态并清空临时键
    g["guard_last"] = g["guard_target"]
    g["dreamer_last"] = g["dreamer"]
    g["guard_target"] = None
    g["dreamer"] = None
    g["dream_twice"] = False
    g["_wolf_knife_prefs"] = []
    g["knife_second"] = None
    g["witch_save_target"] = None
    g["witch_poison_target"] = None
    g["poison_actor"] = None
    g["mech_guard_target"] = None
    g["mech_poison_target"] = None
    g["feared_tonight"] = None
    g["pending_deaths"] = []
    for act in config.BOARDS[g.board_id]["night_order"]:
        NIGHT_HANDLERS[act](g, comm)
    _resolve(g, comm)


def _notify_roles(g, comm):
    if not comm:
        return
    for p in g.players:
        if p.human:
            extra = "（你不知道队友是谁，队友也不知道你）" if p.role in config.SMALL_WOLF_ROLES else ""
            comm.ui_log(f"你的底牌：{p.role}{extra}")


def _count_invalid(g, pid: int, phase: str) -> None:
    """E-01#3：目标解析失败计数（eval_meta.invalid_targets[pid] += 1）。输入：g/座位/相位；输出：None；不抛。"""
    em = g.setdefault("eval_meta", {})
    it = em.setdefault("invalid_targets", {})
    it[pid] = int(it.get(pid, 0)) + 1


def _pick_target(g, comm, p, phase, cands, extra_task, temp=0.3, mt=20, retries=1):
    """通用目标选择（C-01 统一 parse_seat；C-03 强制行动 retries=2）：
    解析失败重问（retries-1 次）；可选行动 retries=1，未给合法目标 → None（空刀/空守语义）。
    P-02：parse_seat 内置否定拒绝。E-01#3：每次解析失败计 invalid_targets；A-05：失败记 schema_reject 事件。"""
    if not cands:
        return None
    for attempt in range(retries):
        if p.human:
            raw = comm.human_speech(f"{extra_task} 候选 {cands}") if comm else ""
        else:
            a = ports.ask_decide(g, p, phase, extra_task=f"{extra_task} 候选{cands}，只回座位号。", temperature=temp, max_tokens=mt)
            raw = str(a.get("content") or "")  # 包 16 顺手修：人类分支不经 a
        t = parse_seat(raw, cands)
        if t is not None:
            return t
        _count_invalid(g, p.id, phase)  # E-01#3
        schema.reject(g, phase, p.id, raw, "目标未解析或不在候选")  # A-05：拒绝并记日志
        if attempt < retries - 1:
            extra_task = extra_task + "（上次未给出合法座位号，必须选择）"
    return None


# ── 梦魇 ──
def _fear_action(g, comm):
    nms = [p for p in alive(g) if p.role == "梦魇"]
    if not nms:
        return
    nm = nms[0]
    cands = [p.id for p in alive(g) if p.id != nm.id and p.id != g["fear_last"]]
    if not cands:
        if comm and nm.human:
            comm.ui_log("无合法恐惧目标（不可连恐同一人），今夜跳过", "sys")
        return
    t = _pick_target(g, comm, nm, "fear", cands, "选择今晚恐惧目标（不可连恐同一目标）。", temp=0.3, mt=20, retries=2)
    if t is None:
        return
    g["feared_tonight"] = t
    g["fear_last"] = t
    g["night_log"].append({"night": g["day"], "kind": "恐惧", "target": t, "actor": nm.id})
    events.emit(g, "fear", nm.id, target=t)  # S22-03
    if comm:
        if nm.human:  # V-03：梦魇信息仅本人可见
            comm.ui_log(f"你恐惧了 {t}号", "wolf")
        if by_id(g, t).human:  # 知情机制表：目标被告知
            comm.ui_log("你被梦魇恐惧，今夜技能失效", "evt")


# ── 守卫（含机械狼学习守护）──
def _guard_action(g, comm):
    actors = []
    gd = next((p for p in alive(g) if p.role == "守卫"), None)
    if gd:
        actors.append((gd, False))
    mw = next((p for p in alive(g) if p.role == "机械狼"), None)
    if mw and g["mech_learned"] == "守卫" and not g["mech_guard_used"] \
            and g["day"] > g["mech_learn_night"]:
        actors.append((mw, True))
    for actor, is_mech in actors:
        if (not is_mech) and g["feared_tonight"] == actor.id:
            if comm and actor.human:
                comm.ui_log("你被梦魇恐惧，今夜无法守护", "sys")
            continue
        cands = [q.id for q in alive(g) if is_mech or q.id != g["guard_last"]]
        t = _pick_target(g, comm, actor, "guard", cands, "选择今晚守护目标（想空守回 0；真守卫不可连守昨晚）。", temp=0.3, mt=20)
        if is_mech:
            g["mech_guard_target"] = t
            if t:
                g["mech_guard_used"] = True
        else:
            g["guard_target"] = t
            if t:
                g["night_log"].append({"night": g["day"], "kind": "守", "target": t, "actor": actor.id, "mech": is_mech})


def _do_check(g, comm, p, phase, kind):
    cands = [q.id for q in alive(g) if q.id != p.id]
    t = _pick_target(g, comm, p, phase, cands, "选择今晚查验目标（显示具体身份）。", retries=2)
    if t is None:
        return
    result = by_id(g, t).role
    g["night_log"].append({"night": g["day"], "kind": kind, "target": t, "actor": p.id, "result": result})
    if p.human and comm:
        comm.ui_log(f"🔮 {kind}：{t}号是 {result}", "evt")


def _gargoyle_action(g, comm):
    gs = [p for p in alive(g) if p.role == "石像鬼"]
    if not gs:
        return
    _do_check(g, comm, gs[0], "gargoyle", "石像鬼查")


def _dream_action(g, comm):
    ds = [p for p in alive(g) if p.role == "摄梦人"]
    if not ds:
        return
    dw = ds[0]
    cands = [p.id for p in alive(g) if p.id != dw.id]
    t = _pick_target(g, comm, dw, "dream", cands, "选择今晚摄梦目标（必须选，不可摄自己）。", retries=2)  # C-03
    if t is None:
        return
    if g["dreamer_last"] == t:
        g["dream_twice"] = True  # 连续两晚摄同一人 → 梦游者将死亡
    g["dreamer"] = t
    g["night_log"].append({"night": g["day"], "kind": "摄梦", "target": t, "actor": dw.id})


def _learn_action(g, comm):
    mws = [p for p in alive(g) if p.role == "机械狼"]
    if not mws or g["mech_learned"]:
        return
    mw = mws[0]
    cands = [p.id for p in alive(g) if p.id != mw.id]
    t = _pick_target(g, comm, mw, "learn", cands, "选择学习对象（全场一次，可以不学）。优先学习强神：女巫/守卫/通灵师。", temp=0.3, mt=20)
    if t is None:  # 可选行动：不给目标即跳过
        return
    g["mech_learned"] = by_id(g, t).role
    g["mech_learn_night"] = g["day"]
    g["night_log"].append({"night": g["day"], "kind": "学习", "target": t, "actor": mw.id})
    if mw.human and comm:
        comm.ui_log(f"🎓 你学习了 {t}号 的技能：{g['mech_learned']}", "evt")


# ── 狼刀：C-01 夜聊多轮自由对话 ──
def _knife_candidates(g):
    """刀口候选：排除知情狼队友；机械狼/石像鬼是合法误刀目标（互不知晓）。"""
    return [p.id for p in alive(g) if p.role not in config.WOLF_TEAM_ROLES]


def _parse_tactic(raw):
    for t in config.TACTICS:
        if t in (raw or ""):
            return t
    return None


def _affirmed(g, target) -> bool:
    """本夜狼频道里是否有人肯定提出刀 target（B-62/C-01 分界：只有被肯定提过，"不同意"才算反对；协商无果的兜底不算）。输入：g、目标座位；输出：bool；不抛。"""
    if target is None:
        return False
    key = f"刀{target}号"
    for e in g.get("wolf_channel") or []:
        txt = str((e or {}).get("text") or "")
        if key in txt and not negates(txt, "刀"):
            return True
    return False


def _disagrees(txt) -> bool:
    """反对判定唯一出口（B-62）：明说"不同意"，或未被否定的"反对"。输入：发言原文；输出：bool；不抛。"""
    return ("不同意" in txt) or ("反对" in txt and not negates(txt, "反对"))


def _agrees(txt) -> bool:
    """同意判定唯一出口（B-62）。输入：发言原文；输出：bool；不抛。"""
    return ("同意" in txt) and not negates(txt, "同意")


def _knife_basis(g) -> dict:
    """刀口依据（E-02）：每个 AI 座位的画像行（database.basis_for）；无库/无档案 → 空串。返回 {pid: 行}。"""
    try:
        return database.basis_for(database.load(), g)
    except Exception:  # noqa: BLE001 —— 数据库不可用不阻塞夜聊（依据退化为"无画像"）
        return {p.id: "" for p in g.players}


def _reactive_line(g, w) -> str:
    """X22-04：反应型人设（aggression ≥ REACTIVE_MIN）须引用前一位发言原话再表态。"""
    per = g.personas.get(w.id) or {}
    return "你是反应型人设：开口第一句必须引用前一位发言的原话（≤20字）再表态。" if float(per.get("aggression", 0.5)) >= REACTIVE_MIN else ""


def _talk_prompt(g, w, goods, basis, prev_lines, rnd) -> str:
    """夜聊单轮提示（C-01）：本轮任务＋画像依据＋前文引用（X22-04：10×200 字）＋分工提醒＋反应型接话要求。输入：g/发言狼/候选/画像行/前文/轮次；输出：提示串；不抛。"""
    prof = "\n".join(f"- {basis.get(t, '')}" for t in goods[:6])
    prev = "\n".join(prev_lines[-PREV_KEEP:])
    return (f"狼队夜聊 第{rnd}/{TALK_ROUNDS} 轮。今夜刀口候选：{goods}。\n"
            f"【数据库画像·刀口依据（禁止随机刀/座位概率刀）】\n{prof}\n"
            + ("【前文】\n" + prev + "\n" if prev else "")
            + _reactive_line(g, w)
            + "发言格式：'刀X号|理由' 或 '同意X号|理由' 或 '反对X号|理由'——理由必须引用画像或前文。"
            + ("你是分工中的悍跳位：发言可配合白天悍跳铺垫。" if g.get("wolf_jumper") == w.id else ""))


def _night_talk(g, comm, actors, basis, goods, rounds=TALK_ROUNDS, prev_lines=None) -> list:
    """C-01：夜聊多轮循环。输入：g/comm/actors（知情狼）/画像行/候选/轮数/前文列表（可选，供闲聊轮复用）；
    输出：站位列表 [(pid, stance_target, raw)]；副作用：每轮发言写 g["wolf_channel"]（全文，人类知情狼可见）；
    D-05：发言经 check_speech 校验，违规仅记事件（夜聊不强制三段式）——每只狼都校验（v22 修复缩进）。"""
    from engine import meta
    stances: dict = {}
    prev_lines = prev_lines if prev_lines is not None else []
    for rnd in range(1, rounds + 1):
        for w in actors:
            prompt = _talk_prompt(g, w, goods, basis, prev_lines, rnd)
            if w.human:
                raw = comm.human_speech(f"🐺 {prompt}") if comm else ""
            else:
                a = ports.ask_decide(g, w, "wolf_chat", extra_task=prompt + meta.tactic_line(g, w), temperature=config.TEMPERATURE["wolf_chat"], max_tokens=config.MAX_TOKENS["wolf_chat"])
                raw = str(a.get("content") or "")  # 包 16 顺手修：人类分支不经 a
            m = re.search(r"刀\s*(\d+)\s*号", raw)
            stance_target = int(m.group(1)) if m else None
            if stance_target is not None and (is_negated(raw, "刀") or negates(raw, "刀")):
                stance_target = None  # P-02：不刀X号/不同意刀X号/反对刀X号 不计提案
            if stance_target is None and _agrees(raw):
                m2 = re.search(r"(\d+)\s*号", raw)
                stance_target = int(m2.group(1)) if m2 else None
            stances[w.id] = (stance_target, raw)  # 末轮立场为准（前文全部保留在频道）
            g["wolf_channel"].append({"day": g["day"], "round": rnd, "pid": w.id, "text": raw})
            prev_lines.append(f"{w.id}号：{raw[:PREV_CHARS]}")  # X22-04：前文引用 200 字
            tac = _parse_tactic(raw)
            if tac:
                g["wolf_tactic_log"].append({"day": g["day"], "pid": w.id, "tactic": tac})
            viol = speech_rules.check_speech(raw)  # v22：缩进修复——每只狼都校验
            for v in viol:  # D-05：夜聊结构违规只记事件，不重写
                glog.log_event(g, "schema_reject", w.id, phase="wolf_chat", raw=raw[:60], reason=v)
    return [(pid, t, raw) for pid, (t, raw) in stances.items()]


def _chat_round(g, comm, actors, prev_lines) -> list:
    """X22-04 夜聊闲聊轮（T2-4 社交化）：每夜 CHAT_ROUNDS 轮非刀口话题；不解析站位。
    前文引用 10×200 字；反应型人设须引用前一位。记录进 wolf_channel（kind="chat"，round 自 TALK_ROUNDS+1 起）。不抛。"""
    out: list = []
    for i in range(CHAT_ROUNDS):
        for w in actors:
            prompt = (CHAT_TEMPLATE.format(r=i + 1, n=CHAT_ROUNDS) + "\n【前文】\n" + "\n".join(prev_lines[-PREV_KEEP:]) + "\n" + _reactive_line(g, w) + "只回一句闲聊。")
            if w.human:
                raw = comm.human_speech(f"🐺 {prompt}") if comm else ""
            else:
                a = ports.ask_decide(g, w, "wolf_chat", extra_task=prompt, temperature=config.TEMPERATURE["wolf_chat"], max_tokens=config.MAX_TOKENS["wolf_chat"])
                raw = str(a.get("content") or "")
            if not raw.strip():
                continue
            g["wolf_channel"].append({"day": g["day"], "round": TALK_ROUNDS + 1 + i, "pid": w.id, "text": raw, "kind": "chat"})
            prev_lines.append(f"{w.id}号：{raw[:PREV_CHARS]}")
            out.append(raw)
    return out


def _aggregate_knife(g, comm, actors, stances, goods):
    """提案聚合：合法目标众数提案；协商无果 → 逐狼独立决策兜底（平票取最低位，确定性）。"""
    lead = Counter(t for _, t, _ in stances if t and t in goods).most_common(1)
    proposal = lead[0][0] if lead else None
    if proposal is None:
        prefs = []
        for w in actors:
            t = _pick_target(g, comm, w, "knife", goods, "协商无果，你独立选择今夜刀口（可空刀）。", temp=0.4, mt=20)
            if t is not None:
                prefs.append(t)
        if prefs:
            cnt = Counter(prefs)
            best = max(cnt.values())
            proposal = min(t for t, c in cnt.items() if c == best)
    return proposal


def _render_blackboard(g, comm, actors):
    """D-08 黑板（R-21-7：全文显示，B-02 去截断）——人类知情狼可见本夜夜聊全文（刀口轮＋闲聊轮；不含 AI 私密判读）。"""
    if comm and any(w.human for w in actors) and g["wolf_channel"]:
        window = (TALK_ROUNDS + CHAT_ROUNDS) * max(1, len(actors))
        recent = g["wolf_channel"][-window:]
        comm.ui_log("【狼队黑板】" + " / ".join(
            (f"{e['pid']}号" if e.get("pid") else "【协商】") + f"(第{e.get('round', 0)}轮)：" + e["text"] for e in recent), "wolf")


def _wolf_round(g, comm):
    """狼队协商编排（A-07＋C-01）：分工 → 夜聊 ≥3 轮 → 闲聊轮（X22-04）→ 提案聚合 → 反驳轮 → 刀口落地 → 计划槽（D22-10/11）→ G-03 knife 快照 → D-08 黑板。
    最后一狼无人接刀 → _last_wolf_knife 补位。"""
    actors = [w for w in alive(g) if w.role in config.WOLF_TEAM_ROLES]  # 机械狼/石像鬼不参与
    if not actors:
        return _last_wolf_knife(g, comm)  # 小狼全灭：机械狼/石像鬼独立接刀（封板 R-79）
    goods = _knife_candidates(g)
    if not goods:
        return None
    g["wolf_strategy"] = wolfplan.pick_strategy(g)  # D22-10：策略由打法偏好计算（替换 rng.choice）
    g["wolf_jumper"] = wolfplan.pick_jumper(g) or g.get("wolf_jumper")  # D22-10：悍跳位由能力＋板况计算
    ports.wolf_channel_round(g, actors)  # 结构化分工采集 → g["wolf_plan"]
    basis = _knife_basis(g)  # E-02 画像行（刀口依据）
    prev_lines: list = []
    stances = _night_talk(g, comm, actors, basis, goods, prev_lines=prev_lines)  # C-01 夜聊 ≥3 轮
    _chat_round(g, comm, actors, prev_lines)  # X22-04 闲聊轮（非刀口）
    proposal = _aggregate_knife(g, comm, actors, stances, goods)
    # 有界反驳轮：只对不同者追问，提案人可改刀，结果全队可见
    objections = [(pid, txt) for pid, t, txt in stances if proposal and not _agrees(txt) and ((_disagrees(txt) and _affirmed(g, proposal)) or (t is not None and t != proposal))]  # C-01+B-62：否定句站位 None 不算反对；明说"不同意"算  # C-01：否定句站位为 None，不算反对
    if objections and proposal:
        for pid, txt in objections:
            g["wolf_channel"].append({"day": g["day"], "round": TALK_ROUNDS + CHAT_ROUNDS + 1, "pid": pid, "text": f"（反对刀{proposal}号）{txt}"})
        proposer = next((pid for pid, t, _ in stances if t == proposal), None)
        if proposer and not by_id(g, proposer).human:
            a = ports.ask_decide(g, by_id(g, proposer), "wolf_chat", extra_task=f"队友反对刀{proposal}号：{[t for _, t in objections]}。"
                                "坚持或改刀，输出'刀X号|理由'。", temperature=0.7, max_tokens=120)
            raw2 = str(a.get("content") or "")
            m = re.search(r"刀\s*(\d+)\s*号", raw2)
            if m and int(m.group(1)) in goods and not (is_negated(raw2, "刀") or negates(raw2, "刀")):
                proposal = int(m.group(1))
        g["wolf_channel"].append({"day": g["day"], "round": TALK_ROUNDS + CHAT_ROUNDS + 2, "pid": 0, "text": f"（协商结果：今夜刀口定为{proposal}号）"})
    g["_wolf_knife_prefs"] = [proposal] if proposal else []
    if proposal:
        g["night_log"].append({"night": g["day"], "kind": "刀", "target": proposal, "by": [w.id for w in actors]})
        events.emit(g, "knife", actors[0].id, target=proposal)  # S22-03
    wolfplan.apply(g, actors, proposal)  # D22-10/11：计划槽（knife/fear/jumper/frame/fake_gold）进黑板
    # G-03：刀口决策快照（raw＝夜聊全文汇总；basis＝夜聊协商＋数据库画像）
    raw_all = "／".join(f"{pid}:{txt[:60]}" for pid, _, txt in stances)
    basis_txt = "夜聊协商" + ("".join(f"；画像:{basis.get(w.id)}" for w in actors if basis.get(w.id)) or "；画像:无档案")
    glog.log_decision(g, "knife", actors[0].id if actors else 0, basis=basis_txt[:80], raw=raw_all, parsed=proposal, state={"participants": [w.id for w in actors]})
    _render_blackboard(g, comm, actors)
    return proposal


def _last_wolf_knife(g, comm):
    """最后一狼独立接刀（P0-6 + 封板 R-79）：机械狼学狼人可双刀（一次性破盾刀）。"""
    loners = [w for w in alive(g) if w.role in config.WOLF_ROLE_NAMES]
    if not loners:
        return None
    lo = loners[0]
    goods = _knife_candidates(g)
    if not goods:
        return None
    t = _pick_target(g, comm, lo, "knife", goods, "你是最后一狼，独立选择今夜刀口（可空刀）。", temp=0.4, mt=20)
    g["_wolf_knife_prefs"] = [t] if t else []
    if t:
        g["night_log"].append({"night": g["day"], "kind": "刀", "target": t, "by": [lo.id]})
        events.emit(g, "knife", lo.id, target=t)  # S22-03
    wolfplan.apply(g, [lo], t)
    if lo.role == "机械狼" and g["mech_learned"] == "狼人" and not g["mech_double_used"]:
        cands2 = [x for x in goods if x != t]
        if cands2:
            t2 = _pick_target(g, comm, lo, "knife", cands2, "你可以选择追刀第二人（破盾刀：无视守护与解药）。", temp=0.4, mt=20)
            if t2:
                g["knife_second"] = t2
                g["mech_double_used"] = True
                g["night_log"].append({"night": g["day"], "kind": "追刀", "target": t2, "actor": lo.id})
    if isinstance(g.get("wolf_plan"), dict):
        g["wolf_plan"]["knife"] = t
    return t


# ── 女巫 ──
def _witch_action(g, comm) -> None:
    """女巫夜间编排（1d-04/B-75 拆分）。feared → _witch_feared_note；not feared → _witch_potion；学习毒在外。"""
    ws = [p for p in alive(g) if p.role == "女巫"]
    if ws:
        witch = ws[0]
        f = witch.flags
        save_ok = f.get("antidote", 0) > 0
        poison_ok = f.get("poison", 0) > 0
        knife = g["_wolf_knife_prefs"][0] if g["_wolf_knife_prefs"] else None
        knows_knife = save_ok  # 封板定案：有解药才知刀口
        if g["feared_tonight"] == witch.id:
            _witch_feared_note(g, comm, witch, knife, knows_knife)
        else:
            _witch_potion(g, comm, witch, knife, knows_knife, save_ok, poison_ok)
    _mech_learned_poison(g, comm)


def _witch_feared_note(g, comm, witch, knife, knows_knife) -> None:
    """C-02：被恐惧仍知刀口——写 night_log"刀口告知"（有解药时）；人类日志门控（B-75）。"""
    if knife and knows_knife:
        g["night_log"].append({"night": g["day"], "kind": "刀口告知", "target": knife, "actor": witch.id})
    if witch.human and comm:
        if knife and knows_knife:
            comm.ui_log(f"你被梦魇恐惧，今夜无法用药；今夜刀口是{knife}号", "evt")
        else:
            comm.ui_log("你被梦魇恐惧，今夜无法用药", "evt")


def _witch_potion(g, comm, witch, knife, knows_knife, save_ok, poison_ok) -> None:
    """女巫用药流程（D-01 诈药识别/毒口钓鱼/骗毒反制提示进 extra_task）。封板判定1：女巫全程不可自救。"""
    f = witch.flags
    hint = (f"今晚刀口是{knife}号。" if (knife and knows_knife) else ("今晚有人被刀但你无解药，不知刀口。" if knife else "今晚无人被刀。"))
    d01 = ("用药博弈提示：狼可能诈跳女巫骗你的解药；毒口要钓真狼——对'自称神职但无报验'的可疑位下毒；"
           "若你已用毒，别在发言里承认（骗毒反制）。" if poison_ok or save_ok else "")
    if witch.human:
        raw = comm.human_speech(f"女巫：{hint}解药{'有' if save_ok else '无'}毒药{'有' if poison_ok else '无'}。可 救 / 毒X号 / 不用") if comm else "不用"
    else:
        a = ports.ask_decide(g, witch, "witch", extra_task=hint + f"解药{'有' if save_ok else '无'}毒药{'有' if poison_ok else '无'}。"
                             f"选择：救/毒X号/不用，只回选择。" + ("注意：全程不可自救。" if knife == witch.id else "") + d01, temperature=0.3, max_tokens=20)
        raw = str(a.get("content") or "")
    save_t = poison_t = None
    wants_save = ("救" in raw) and not negates(raw, "救")
    if save_ok and knife and knife != witch.id and wants_save:  # 封板判定1：女巫全程不可自救（P1-8）
        save_t = knife
        f["antidote"] = 0
        g["witch_used"]["antidote"] = True
        g["night_log"].append({"night": g["day"], "kind": "救", "target": knife, "actor": witch.id})
    m = re.search(r"毒\s*(\d+)", raw)
    if poison_ok and m and not save_t and not (is_negated(raw, "毒") or negates(raw, "毒")):
        t = int(m.group(1))
        if t in [p.id for p in alive(g)]:
            poison_t = t
            f["poison"] = 0
            g["witch_used"]["poison"] = True
            g["night_log"].append({"night": g["day"], "kind": "毒", "target": t, "actor": witch.id})
    g["witch_save_target"] = save_t
    g["witch_poison_target"] = poison_t
    if poison_t is not None:
        g["poison_actor"] = witch.id


def _mech_learned_poison(g, comm) -> None:
    """机械狼学习毒药（次夜起一瓶；可毒任意存活含自己）。"""
    mw = next((p for p in alive(g) if p.role == "机械狼"), None)
    if mw and g["mech_learned"] == "女巫" and not g["mech_poison_used"] \
            and g["day"] > g["mech_learn_night"]:
        if mw.human:
            raw = comm.human_speech(f"机械狼（学习毒药，一瓶）：毒谁？候选{[q.id for q in alive(g)]}（回 0=不毒）") if comm else ""
        else:
            a = ports.ask_decide(g, mw, "witch", extra_task="你学习了女巫的毒药（一瓶）。可毒一人或不用。只回：毒X号 或 不用。", temperature=0.3, max_tokens=20)
            raw = str(a.get("content") or "")
        m = re.search(r"毒\s*(\d+)", raw)
        if m and not (is_negated(raw, "毒") or negates(raw, "毒")):
            t = int(m.group(1))
            if t in [q.id for q in alive(g)]:
                g["mech_poison_target"] = t
                g["mech_poison_used"] = True
                g["night_log"].append({"night": g["day"], "kind": "学习毒", "target": t, "actor": mw.id})


def _seer_action(g, comm):
    """预言家必须查验；机械狼永远验出"狼人"。D-03：提示留验节奏（警上跳 vs 压验）。
    snap-004 包 16（C-03 恢复）：经 _pick_target(retries=2)——强制行动解析失败重问一次；E-01#3 计数与 schema 拒绝记录由 _pick_target 承接。"""
    ss = [p for p in alive(g) if p.role == "预言家"]
    if not ss:
        return
    seer = ss[0]
    if g["feared_tonight"] == seer.id:
        if comm and seer.human:
            comm.ui_log("你被梦魇恐惧，今夜无法查验", "sys")
        return
    cands = [p.id for p in alive(g) if p.id != seer.id]
    t = _pick_target(g, comm, seer, "seer", cands, "选择今晚查验目标（必须选）。留验节奏：验到查杀再考虑警上跳，验到金水可先压。", temp=0.3, mt=20, retries=2)  # C-03（F-07）
    if t is None:
        return
    result = "狼人" if by_id(g, t).role in config.WOLF_ROLE_NAMES else "好人"  # N-2（金丝雀锚点）
    g["night_log"].append({"night": g["day"], "kind": "验", "target": t, "actor": seer.id, "result": result})
    if seer.human and comm:
        comm.ui_log(f"🔮 查验结果：{t}号是 {result}", "evt")


def _medium_action(g, comm):
    ms = [p for p in alive(g) if p.role == "通灵师"]
    if ms:
        _do_check(g, comm, ms[0], "medium", "通灵")
    mw = next((p for p in alive(g) if p.role == "机械狼"), None)
    if mw and g["mech_learned"] == "通灵师" and g["day"] > g["mech_learn_night"]:
        _do_check(g, comm, mw, "medium", "学习验")


def _gravekeeper_action(g, comm):
    """守墓人 v2.4：夜间验尸上一个白天被公投放逐者（仅阵营）。"""
    gk = next((p for p in alive(g) if p.role == "守墓人"), None)
    if gk is None:
        return
    exiled = [d for d in g.deaths if d.get("cause") == "放逐" and d.get("day") == g["day"] - 1]
    if not exiled:
        g["night_log"].append({"night": g["day"], "kind": "守墓", "target": None, "actor": gk.id, "result": "无信息"})
        if gk.human and comm:
            comm.ui_log("🪦 守墓人：上一个白天无人被放逐，今夜无信息", "evt")
        return
    d = exiled[-1]
    camp = "狼人" if d.get("role") in config.WOLF_ROLE_NAMES else "好人"  # G-5（金丝雀锚点）
    g["night_log"].append({"night": g["day"], "kind": "守墓", "target": d["pid"], "actor": gk.id, "result": camp})
    if gk.human and comm:
        comm.ui_log(f"🪦 守墓人验尸：{d['pid']}号是{camp}（仅知阵营）", "evt")


for _name, _fn in [("guard", _guard_action), ("gargoyle", _gargoyle_action), ("dream", _dream_action), ("nightmare", _fear_action), ("wolf_knife", _wolf_round), ("witch", _witch_action), ("seer", _seer_action), ("medium", _medium_action), ("learn", _learn_action), ("gravekeeper", _gravekeeper_action)]:
    NIGHT_HANDLERS[_name] = _fn


# ── 结算 ──
def _resolve(g, comm):
    deads = []
    if g["dream_twice"] and g["dreamer"]:
        deads.append((by_id(g, g["dreamer"]), "梦游二次", None))
    for tgt, cause in [(g["_wolf_knife_prefs"][0] if g["_wolf_knife_prefs"] else None, "夜刀"), (g["knife_second"], "双刀")]:
        if tgt is None:
            continue
        v = by_id(g, tgt)
        if g["dreamer"] == tgt:
            continue
        if cause == "双刀":
            deads.append((v, "双刀", "破盾刀"))
            continue
        guarded = (g["guard_target"] == tgt or g["mech_guard_target"] == tgt)
        saved = (g["witch_save_target"] == tgt)
        if guarded and saved:
            g["guard_blocked"] = True
            deads.append((v, "夜刀", "同守同救"))
        elif guarded or saved:
            pass
        else:
            deads.append((v, "夜刀", None))
    pt, pa = g["witch_poison_target"], g["poison_actor"]
    if pt is not None:
        if g["dreamer"] == pt:
            pass
        elif g["mech_guard_target"] == pt:
            deads.append((by_id(g, pa), "反伤", "学习守护反弹毒药"))
        else:
            deads.append((by_id(g, pt), "毒杀", None))
    mt = g["mech_poison_target"]
    if mt is not None and g["dreamer"] != mt:
        deads.append((by_id(g, mt), "毒杀", "学习毒药"))
    dw = next((p for p in g.players if p.role == "摄梦人"), None)
    if dw and any(p.id == dw.id for p, _, _ in deads) and g["dreamer"] and g["dreamer"] != dw.id:
        if not any(p.id == g["dreamer"] for p, _, _ in deads):
            deads.append((by_id(g, g["dreamer"]), "梦游连坐", None))
    uniq = {}
    for p, cause, note in deads:
        if p.alive:
            uniq.setdefault(p.id, (p, cause, note))
    first_night = (g["day"] == 1)
    for p, cause, note in uniq.values():
        p.alive = False
        rec = Death(day=g["day"], pid=p.id, cause=cause, role=p.role)
        if note:
            rec["note"] = note
        g.deaths.append(rec)
        g["pending_deaths"].append({"pid": p.id, "cause": cause, "lw": first_night})
    knife = g["_wolf_knife_prefs"][0] if g["_wolf_knife_prefs"] else None
    if knife:
        g["knife_results"].append({"day": g["day"], "target": knife, "died": knife in uniq})
