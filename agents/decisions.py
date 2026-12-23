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
from agents.speech_gen import _TRACKED_PHRASES, ACTIONS, action_dist, fallback_speech, ai_speech, _single_stage_speech, _outline_task, _two_stage_speech, _parse_speech  # noqa: F401 门面转出

_TARGET_PHASES = {"guard", "fear", "seer", "medium", "gargoyle", "dream", "learn", "knife", "gun", "badge", "duel", "detonate", "sheriff_call", "witch"}
TWO_STAGE = False  # X22-01 开关：默认 False＝旧单阶段路径（零行为变化）
ACTION_VERSION = "v22.0-snap-007"  # D22-03：Action schema 版本（决策日志与快照绑定）


def strategy_desc(g) -> str:
    """D-02：本局狼队策略的 desc（config.WOLF_STRATEGIES 按 name 查）；未命中返回空串。输入：g；输出：str；不抛。"""
    name = g.get("wolf_strategy") or ""
    for s in config.WOLF_STRATEGIES:
        if s.get("name") == name:
            return f"{name}：{s.get('desc', '')}"
    return name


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

