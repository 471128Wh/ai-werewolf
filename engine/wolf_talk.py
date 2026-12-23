# -*- coding: utf-8 -*-
"""狼队协商：分工、夜聊 ≥3 轮、闲聊轮、提案聚合、反驳轮（B-62/C-01 分界）、刀口落地、黑板；常量 TALK_ROUNDS/CHAT_ROUNDS。自 engine.night 拆出。"""
import re
from collections import Counter
import config
from engine.types import by_id
from engine.state import alive
from engine import emotion, ports, glog, schema, speech_rules, database, wolfplan, events
from engine.parse import parse_seat, negates, is_negated
from engine.records import Death
from engine.night_actions import _pick_target


TALK_ROUNDS = 3  # C-01：夜聊至少 3 轮


CHAT_ROUNDS = 1  # X22-04：每夜 ≥1 轮非刀口闲聊


PREV_KEEP, PREV_CHARS = 10, 200  # X22-04：前文引用 10×200 字


REACTIVE_MIN = 0.6  # X22-04：反应型人设阈值（aggression）


CHAT_TEMPLATE = "狼队闲聊 第{r}/{n} 轮（非刀口话题）：聊一句白天的表现、谁像神、或你自己的日常；不谈刀口。"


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
