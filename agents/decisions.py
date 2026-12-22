# -*- coding: utf-8 -*-
"""决策层：多模型路由 + 发言/决策 + 判读存储 + 情绪标注 + 狼队分工。
v21.0 snap-004 层 4：
- D-02：WOLF_STRATEGIES 的 desc 进 prompt（wolf_channel_round 的团队策略行——原只存 name，三条策略形同虚设）
- D-06 few_shot 单源：首日开场白参考经 agents/persona.few_shot（仅风格参考，不整句照抄——D-05 校验）
- D-01：诈药识别提示进 witch 相位提示（女巫侧）与 wolf 相位（狼侧：诈药/毒口钓鱼/骗毒反制）
G-03 写点：ai_decide／ai_speech 记 decide／speech 快照（raw＝LLM 原始回复全文）。
v22.0-snap-007（阶段 8）：
- S22-02：结构化解析器开关接线——ports.parser().normalize(d, phase) 命中即覆盖正则归一化（默认 RegexParser＝旧路径）
- D22-03：Action 版本绑定——决策日志记 schema 版本 ACTION_VERSION；witch_action(d) 把 {save|poison|none} 绑定到归一化用药原文
- N22-06：决策快照 state 记 prompts.snapshot_version()（模板版本＋A/B 变体）——改提示词过快照 diff
- X22-01 两阶段发言（TWO_STAGE 开关，默认关＝旧单阶段）：①大纲 JSON（动作序列取自 ACTIONS 动作库，按人设动作分布给参考；
  含 read 动作＝"读法"）→ ②事实核对（evidence.check_fact，清单外＝猜测不得当事实）→ ③正文；记忆字段在大纲阶段落库
- A22-03：两阶段两次调用共用 prompts.stable_prefix（≤2K 逐字节稳定，供前缀缓存复用）
金丝雀锚点：`1 <= tgt <= 12 and tgt != p.id`（store_emotion_read）。"""
from __future__ import annotations
import json
import config
from agents import llm, prompts
from agents import persona as persona_blocks
from engine import emotion, recall, meta, focus, glog, evidence, ports

_TARGET_PHASES = {"guard", "fear", "seer", "medium", "gargoyle", "dream", "learn", "knife", "gun", "badge", "duel", "detonate", "sheriff_call", "witch"}
_TRACKED_PHRASES = ("发言完毕", "我先回应", "下面我来说", "我提出一个新角度", "验证方向", "大家心里清楚", "我心中有数", "先听听大家的发言", "暂时不站边")
TWO_STAGE = False  # X22-01 开关：默认 False＝旧单阶段路径（零行为变化）
ACTIONS = ("定性", "指认", "反驳", "接话", "引证", "归票", "报验", "自证", "反问", "观察", "读法")  # B-3 动作库（"读法"＝read 动作）
ACTION_VERSION = "v22.0-snap-007"  # D22-03：Action schema 版本（决策日志与快照绑定）


def strategy_desc(g) -> str:
    """D-02：本局狼队策略的 desc（config.WOLF_STRATEGIES 按 name 查）；未命中返回空串。输入：g；输出：str；不抛。"""
    name = g.get("wolf_strategy") or ""
    for s in config.WOLF_STRATEGIES:
        if s.get("name") == name:
            return f"{name}：{s.get('desc', '')}"
    return name


def action_dist(persona: dict) -> dict:
    """X22-01（B-3）人设动作分布：aggression 高→指认/反驳/反问/定性；低→观察/接话/自证；归一化为概率。输入：人设；输出：{动作: 概率}；不抛。"""
    try:
        a = float((persona or {}).get("aggression", 0.5))
    except (TypeError, ValueError):
        a = 0.5
    base = {"定性": 0.5 + 0.5 * a, "指认": 0.4 + 0.8 * a, "反驳": 0.3 + 0.7 * a, "接话": 0.6 - 0.3 * a, "引证": 0.6, "归票": 0.5, "报验": 0.4, "自证": 0.5 - 0.3 * a, "反问": 0.3 + 0.6 * a, "观察": 0.7 - 0.5 * a, "读法": 0.3 + 0.2 * a}
    s = sum(base.values())
    return {k: round(v / s, 3) for k, v in base.items()}


def witch_action(d) -> str | None:
    """D22-03 药物博弈决策层（Action 版本绑定 ACTION_VERSION）：{"action": save|poison|none|skip} → 归一化用药原文；非用药动作 → None。"""
    if not isinstance(d, dict):
        return None
    act = str(d.get("action") or "").strip().lower()
    return _normalize_action(d) if act in ("save", "poison", "none", "skip", "救", "毒", "不用") else None


def ai_decide(g, p, phase, extra_task="", temperature=None, max_tokens=None):
    """统一决策出口：夜间行动/投票/枪口/警徽/竞选/归票等。输出契约：优先 JSON {"target", "reason"}；
    _TARGET_PHASES 内解析成功即归一化（正则路径；S22-02 结构化解析器命中则覆盖）；其余降级为纯文本。
    decision_log 落 eval_meta（含 schema 版本）；G-03 decide 快照经 glog（state 含模板版本）。"""
    temp = temperature if temperature is not None else config.TEMPERATURE["decide"]
    mt = max_tokens or config.MAX_TOKENS["decide"]
    sys_p = prompts.build_system_core(g, p)
    if phase == "witch" and p.role in config.WOLF_ROLE_NAMES and "witch" not in (extra_task or ""):
        extra_task += "（狼侧用药博弈：可诈跳女巫骗真女巫的解药；自称女巫却不用药会被好人点出矛盾。）"
    user = prompts.private_info(g, p) + f"\n【当前任务】{extra_task}"
    txt = llm.call_llm(g, p, [{"role": "system", "content": sys_p}, {"role": "user", "content": user}], temp, mt)
    em = g.setdefault("eval_meta", {})
    em.setdefault("decision_log", []).append({"day": g["day"], "phase": phase, "pid": p.id, "task": extra_task[:60], "out": txt[:80], "schema": ACTION_VERSION})
    d = llm.parse_json_block(txt)
    norm = None
    if isinstance(d, dict) and phase in _TARGET_PHASES:
        norm = _normalize_action(d)
        if phase == "witch":
            norm = witch_action(d) or norm  # D22-03：用药动作版本绑定
    try:  # S22-02：结构化解析器开关（默认 RegexParser → None＝旧正则路径）
        sp = ports.parser().normalize(d, phase)
    except Exception:  # noqa: BLE001 —— 解析器异常回落正则归一化
        sp = None
    if isinstance(sp, str) and sp:
        norm = sp
    st = glog.snapshot_state(g, p)
    st["prompt_version"] = prompts.snapshot_version()  # N22-06：决策快照记模板版本
    glog.log_decision(g, "decide", p.id, basis=extra_task, raw=txt, parsed=(norm or txt), state=st)
    if norm is not None:
        return {"content": norm}
    return {"content": txt}


def _normalize_action(d):
    """JSON 决策归一化：返回 content 或 None。F-12 裸号输出"X号"；X-01 detonate 不吞目标。"""
    act = str(d.get("action") or "").strip().lower()
    tgt = d.get("target")
    tgt_s = str(tgt) if tgt is not None and not isinstance(tgt, bool) else ""
    if act in ("duel", "决斗") and tgt_s:
        return f"决斗{tgt_s}号"
    if act in ("detonate", "自爆"):
        return f"自爆带{tgt_s}号" if tgt_s else "自爆"
    if act in ("badge", "transfer", "移交") and tgt_s:
        return f"移交{tgt_s}号"
    if act in ("save", "救"):
        return "救"
    if act in ("poison", "毒") and tgt_s:
        return f"毒{tgt_s}号"
    if act in ("none", "skip", "不用", "不"):
        return "不用"
    return f"{tgt_s}号" if tgt_s else None


def set_phase(phase: str) -> None:
    'A22-02：分相位成本账本上下文（ports 经注入通道调用；engine 不 import agents）。'
    from agents import llm
    llm.set_phase(phase)


def fallback_speech(g, p):
    checks = [e for e in g["night_log"] if e.get("kind") == "验" and e.get("actor") == p.id]
    if p.role == "预言家" and checks:
        e = checks[-1]
        return f"我是{p.id}号，预言家。第{e['night']}夜验的{e['target']}号，{e['result']}，请大家记好这条信息。"
    return f"我是{p.id}号，这轮先表水：我暂时没有新信息，票跟我发言里说的走。"


def ai_speech(g, p, phase="发言", prev=None, prev2=None):
    """发言调用：返回 {text, emotion, read}；解析失败降级纯文本。few_shot 经 persona_blocks（D-06 单源）。
    v22（X22-01）：TWO_STAGE 开且 AI 常规发言 → 两阶段（大纲→正文）；否则旧单阶段。"""
    if TWO_STAGE and not p.human and phase == "发言":
        return _two_stage_speech(g, p, prev, prev2)
    return _single_stage_speech(g, p, phase, prev, prev2)


def _single_stage_speech(g, p, phase, prev, prev2):
    """旧单阶段发言（默认路径，逐字保留）。"""
    sys_p = prompts.build_system_core(g, p)
    user = prompts.private_info(g, p)
    if prev:
        user += (f"\n【上一位发言】{prompts.quote_player(prev)}\n开口第一句直接对上一位说话（点名+针对内容），禁止'我先回应一下'式预告。")
    if prev2:
        user += f"\n【上上位发言】{prompts.quote_player(prev2)}（如相关可一并回应，多线头对话）"
    attackers = g.get("recent_attacks", {}).get(p.id, [])[-3:]
    if attackers:
        user += (f"\n 最近公开攻击过你的座位：{'、'.join(f'{a}号' for a in attackers)}——发言中应予以回应。")
    task = {"警上发言": "这是警长竞选演讲：说明你为什么值得当警长，可以报身份、给出你的判断。",
            "PK": "这是你的 PK 发言：为自己辩护并指出对方的问题。",
            "遗言": "这是你的遗言：只说三样：①你的身份 ②可核实的信息 ③你的票或技能交给谁。"}.get(
        phase, "这是白天的常规发言：回应前面的发言，给出你的判断和放逐建议。")
    user += f"\n【当前任务】{task}"
    if phase == "发言":
        user += f"\n观察任务：{focus.speech_focus(g, p)}。围绕它给出具体判断。"
    fs = persona_blocks.few_shot(g.personas.get(p.id) or {}, any(s["pid"] == p.id and s.get("tag") == "发言" for s in g["speeches"]))
    if fs:
        user += "\n" + fs
    banned = [ph for ph, n in g.get("phrase_counts", {}).items() if n >= 3]
    if banned:
        user += f"\n以下表达已被全场用滥，禁止再用：{banned}。"
    user += ("\n只输出一个 JSON：" '{"text":"发言内容（完整收尾，不戛然而止）","emotion":"要表演的情绪或null",'
             '"read":{"target":座位号,"verdict":"真情绪|疑似表演|难说","why":"20字内依据"},'
             '"belief_deltas":[{"target":座位号,"delta":-2到2}],'
             '"vote_intent":归票目标座位号或null,"memory_note":"想记住的判断或null",'
             '"opponent_reads":[{"target":座位号,"type":"冲锋流|逻辑流|深水流|跟票流|倒钩嫌疑","reason":"一句理由"}]}'
             "\n其中 emotion/read/belief_deltas/vote_intent/memory_note/opponent_reads 可为 null。"
             "\n纪律：引用他人报验/票型必须与发言摘要表一致；发言 200-600 字；禁止编造。")
    txt = llm.call_llm(g, p, [{"role": "system", "content": sys_p}, {"role": "user", "content": user}], config.TEMPERATURE["speech"], config.MAX_TOKENS["speech"])
    speech = _parse_speech(txt, g, p)
    if not speech.get("text"):
        speech["text"] = fallback_speech(g, p)
    glog.log_decision(g, "speech", p.id, basis=phase, raw=txt, parsed=speech["text"][:120], state=glog.snapshot_state(g, p))
    for ph in _TRACKED_PHRASES:
        if ph in speech["text"]:
            pc = g.setdefault("phrase_counts", {})
            pc[ph] = pc.get(ph, 0) + 1
    return speech


def _outline_task(g, p, digest_text: str) -> str:
    """X22-01 大纲任务：动作序列（ACTIONS 动作库；人设动作分布作参考）＋read 动作＋记忆字段；附近期发言作依据。"""
    ad = action_dist(g.personas.get(p.id) or {})
    top = "、".join(f"{k}({v:.2f})" for k, v in sorted(ad.items(), key=lambda kv: -kv[1])[:4])
    return (f"【近期发言】\n{digest_text}\n【两阶段·第一步：只输出大纲 JSON】"
            "{\"actions\":[\"动作:对象或要点\", ...3–5 条]，"
            "\"claim\":\"你要引用的公开事实（报验/票型/身份，须与事前清单一致）或null，"
            "\"emotion\":\"要表演的情绪或null，"
            "\"read\":{\"target\":座位号,\"verdict\":\"真情绪|疑似表演|难说\",\"why\":\"20字内\"}或null，"
            "\"belief_deltas\":[{\"target\":座位号,\"delta\":-2到2}]，\"vote_intent\":归票目标座位号或null，"
            "\"memory_note\":\"想记住的判断或null，\"opponent_reads\":[{\"target\":座位号,\"type\":\"冲锋流|逻辑流|深水流|跟票流|倒钩嫌疑\",\"reason\":\"一句\"}]}"
            f"\n动作取值：{ACTIONS}；你的动作分布（参考，不必照配）：{top}。其中\"读法:X号\"＝对 X 号给一句正/反读法（read 动作）。")


def _two_stage_speech(g, p, prev, prev2):
    """X22-01 两阶段发言（开关 TWO_STAGE）：①大纲 JSON → ②事实核对（evidence.check_fact：清单外＝猜测）→ ③正文。
    前缀复用（A22-03）：两次调用 system 消息同为 prompts.stable_prefix。大纲失败回落单阶段。"""
    sys_p = prompts.stable_prefix(g, p)
    user = prompts.private_info(g, p)
    if prev:
        user += f"\n【上一位发言】{prompts.quote_player(prev)}（开口第一句直接对上一位说话）"
    if prev2:
        user += f"\n【上上位发言】{prompts.quote_player(prev2)}"
    o_txt = llm.call_llm(g, p, [{"role": "system", "content": sys_p}, {"role": "user", "content": user + "\n" + _outline_task(g, p, prompts.speech_digest(g))}], config.TEMPERATURE["speech"], 300)
    o = llm.parse_json_block(o_txt)
    if not isinstance(o, dict) or not o.get("actions"):
        return _single_stage_speech(g, p, "发言", prev, prev2)  # 大纲失败回落旧路径
    side = _parse_speech(json.dumps(o, ensure_ascii=False), g, p)  # 记忆字段在大纲阶段落库
    acts = [str(a).split(":")[0].split("：")[0] for a in (o.get("actions") or [])][:5]
    g.setdefault("eval_meta", {}).setdefault("action_dist", {})[p.id] = acts  # 动作分布（可观测）
    notes = evidence.check_fact(g, p.id, str(o.get("claim") or ""))  # C22-03 事实核对
    body = ("按大纲写发言正文：动作序列=" + "→".join(str(a) for a in o.get("actions") or []) + (f"；你要引用的事实：{str(o.get('claim'))[:80]}" if o.get("claim") else "") + (f"；注意：{'；'.join(notes)}——这些不在公开记录里，正文不得当事实引用" if notes else "") + "\n纪律：三段式（立场/依据/收尾）；200–600 字；引用他人报验/票型必须与事前清单一致；禁止编造。只回正文。")
    b_txt = llm.call_llm(g, p, [{"role": "system", "content": sys_p}, {"role": "user", "content": body}], config.TEMPERATURE["speech"], config.MAX_TOKENS["speech"])
    text = (b_txt or "").strip() or str(side.get("text") or "") or fallback_speech(g, p)
    speech = {"text": text, "emotion": o.get("emotion") or side.get("emotion"), "read": o.get("read") or side.get("read")}
    st = glog.snapshot_state(g, p)
    st["prompt_version"] = prompts.snapshot_version()
    glog.log_decision(g, "speech", p.id, basis="两阶段:" + "→".join(acts), raw=(o_txt or "") + " ⇒ " + (b_txt or ""), parsed=text[:120], state=st)
    for ph in _TRACKED_PHRASES:
        if ph in speech["text"]:
            pc = g.setdefault("phrase_counts", {})
            pc[ph] = pc.get(ph, 0) + 1
    return speech


def _parse_speech(txt, g=None, p=None):
    """解析发言 JSON；失败降级纯文本。X-05：vote_intent 拒 bool 兼容 str。"""
    d = llm.parse_json_block(txt) if txt else None
    if not isinstance(d, dict):
        return {"text": txt or "", "emotion": None, "read": None}
    if g is not None and p is not None:
        recall.update_beliefs(g, p, d.get("belief_deltas"))
        vi = d.get("vote_intent")
        if isinstance(vi, bool):
            vi = None
        elif isinstance(vi, str) and vi.strip().isdigit():
            vi = int(vi)
        if isinstance(vi, int) and 1 <= vi <= 12 and vi != p.id:
            g["vote_intent"][p.id] = vi
        mn = d.get("memory_note")
        if mn:
            notes = g["memory_notes"].get(p.id, [])
            notes.append(str(mn)[:60])
            g["memory_notes"][p.id] = notes[-6:]
        for r in d.get("opponent_reads") or []:
            if not isinstance(r, dict) or str(r.get("type", "")) not in config.OPPONENT_TYPES:
                continue
            try:
                t = int(r.get("target"))
            except (TypeError, ValueError):
                continue
            if 1 <= t <= 12 and t != p.id:
                lst = g["opponent_reads"].setdefault(p.id, [])
                lst.append({"target": t, "verdict": str(r["type"]), "why": str(r.get("reason", ""))[:40], "day": g["day"]})
                g["opponent_reads"][p.id] = lst[-10:]
    return {"text": str(d.get("text") or ""), "emotion": d.get("emotion"), "read": d.get("read")}


def store_emotion_read(g, p, er):
    """判读结果入库：非法目标/非法结论一律拒收，返回 False。"""
    if not (isinstance(er, dict) and er.get("verdict") in ("真情绪", "疑似表演", "难说")):
        return False
    try:
        tgt = int(er.get("target"))
    except (TypeError, ValueError):
        return False
    if not (tgt and 1 <= tgt <= 12 and tgt != p.id):
        return False
    lst = g.setdefault("opponent_reads", {}).setdefault(p.id, [])
    lst.append({"target": tgt, "verdict": er["verdict"], "why": str(er.get("why", ""))[:40], "day": g["day"]})
    g["opponent_reads"][p.id] = lst[-10:]
    return True


def tag_speech_emotion(g, pid, pe):
    mood = g["emotions"][pid]["mood"]
    shown = pe or (mood if mood in emotion.SHOW_MOODS else "无")
    g["speeches"][-1]["emotion_shown"] = shown
    if pe:
        g["speeches"][-1]["performed"] = True


def wolf_channel_round(g, actors):
    """结构化分工采集（D-02：策略 desc 进 prompt）。悍跳唯一化收敛。结果写 g["wolf_plan"]。"""
    j = g.get("wolf_jumper")
    strategy = strategy_desc(g)  # D-02：name＋desc
    plan = []
    for w in actors:
        if w.human:
            plan.append({"pid": w.id, "role": "深水", "target": ""})
            continue
        hint = f"（本局预设悍跳位是{j}号）" if j else ""
        pref = (g.personas.get(w.id) or {}).get("wolf_style", "")
        pref_hint = f"你的打法偏好：{pref}；若与队伍需要冲突，以队伍需要优先。" if pref else ""
        a = ai_decide(g, w, "wolf_role", extra_task=(
            f"确认你的白天分工{hint}。{pref_hint}{meta.tactic_line(g, w)}。"
            "团队策略：" + strategy + "。"
            "只回：'分工|攻击目标'（分工取值：悍跳/倒钩/冲锋/深水/接查杀）。"), temperature=0.6, max_tokens=40)
        c = str(a.get("content") or "").strip()
        d = llm.parse_json_block(c)
        if isinstance(d, dict):
            c = f"{d.get('role') or d.get('action') or '深水'}|{d.get('target') or ''}"
        parts = (c.split("|") + ["", ""])[:2]
        plan.append({"pid": w.id, "role": parts[0].strip() or "深水", "target": parts[1].strip()})
    jumpers = [x for x in plan if x["role"] == "悍跳"]
    if len(jumpers) > 1:
        keeper = (next((x for x in jumpers if x["pid"] == j), None) or min(jumpers, key=lambda x: x["pid"]))
        for x in jumpers:
            if x is not keeper:
                x["role"] = "倒钩"
    elif not jumpers and j and any(w.id == j for w in actors):
        for x in plan:
            if x["pid"] == j:
                x["role"] = "悍跳"
    g["wolf_plan"] = {"day": g["day"], "knife": None, "strategy": strategy, "roles": [f"{x['pid']}号={x['role']}(攻击{x['target'] or '未定'})" for x in plan]}


def farewell_notes(g):
    """终局印象：1 次调用为每个 AI 座位写一句 15 字以内打法印象，写入跨局档案 tells（白名单防幻觉名）。
    顺手修 11：AI 座位数读对局实况。"""
    n_ai = sum(1 for q in g.players if not q.human)
    summary = "；".join(f"{q.id}号·{(g.personas.get(q.id) or {}).get('name', '你')}={q.role}" for q in g.players)
    sys_p = ("你是狼人杀复盘助手。根据全员身份与对局记录，为每个 AI 座位写一句15字以内的打法印象（供以后同局参考，可以调侃）。只输出JSON。")
    user = (f"板子：{config.BOARDS[g.board_id]['name']}；胜方：{g.winner}。\n全员身份：{summary}。\n发言节选：\n{prompts.speech_digest(g)[:1500]}\n"
            f"输出格式：{{\"notes\":{{\"人设名\":\"一句印象\",...}}}}（键=人设名，{n_ai}个AI座位都要有）")
    txt = llm.ask_messages([{"role": "system", "content": sys_p}, {"role": "user", "content": user}], temperature=0.5, max_tokens=800, meta=g.setdefault("eval_meta", {}))
    data = llm.parse_json_block(txt)
    if isinstance(data, dict) and isinstance(data.get("notes"), dict):
        meta.append_tells(data["notes"])
