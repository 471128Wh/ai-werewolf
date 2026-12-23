# -*- coding: utf-8 -*-
"""发言生成（自 agents/decisions.py 拆出）：兜底发言 fallback_speech／ai_speech／单段式 _single_stage_speech／大纲 _outline_task／两段式 _two_stage_speech／解析 _parse_speech（及大纲用的行动分布 action_dist）。行动决策（ai_decide／witch_action）与表演层留 decisions.py；全部名字经 agents.decisions 门面转出。"""
from __future__ import annotations
import json
import config
from agents import llm, prompts
from agents import persona as persona_blocks
from engine import emotion, recall, meta, focus, glog, evidence, ports
def _two_stage() -> bool:
    """两段式发言开关 TWO_STAGE 住在门面 agents.decisions（测试 monkeypatch.setattr(decisions, "TWO_STAGE", True) 重绑门面属性）：
    调用时读门面，重绑后立刻生效。"""
    import sys
    m = sys.modules.get("agents.decisions")
    return bool(getattr(m, "TWO_STAGE", False))




_TRACKED_PHRASES = ("发言完毕", "我先回应", "下面我来说", "我提出一个新角度", "验证方向", "大家心里清楚", "我心中有数", "先听听大家的发言", "暂时不站边")


ACTIONS = ("定性", "指认", "反驳", "接话", "引证", "归票", "报验", "自证", "反问", "观察", "读法")  # B-3 动作库（"读法"＝read 动作）


def action_dist(persona: dict) -> dict:
    """X22-01（B-3）人设动作分布：aggression 高→指认/反驳/反问/定性；低→观察/接话/自证；归一化为概率。输入：人设；输出：{动作: 概率}；不抛。"""
    try:
        a = float((persona or {}).get("aggression", 0.5))
    except (TypeError, ValueError):
        a = 0.5
    base = {"定性": 0.5 + 0.5 * a, "指认": 0.4 + 0.8 * a, "反驳": 0.3 + 0.7 * a, "接话": 0.6 - 0.3 * a, "引证": 0.6, "归票": 0.5, "报验": 0.4, "自证": 0.5 - 0.3 * a, "反问": 0.3 + 0.6 * a, "观察": 0.7 - 0.5 * a, "读法": 0.3 + 0.2 * a}
    s = sum(base.values())
    return {k: round(v / s, 3) for k, v in base.items()}


def fallback_speech(g, p):
    checks = [e for e in g["night_log"] if e.get("kind") == "验" and e.get("actor") == p.id]
    if p.role == "预言家" and checks:
        e = checks[-1]
        return f"我是{p.id}号，预言家。第{e['night']}夜验的{e['target']}号，{e['result']}，请大家记好这条信息。"
    return f"我是{p.id}号，这轮先表水：我暂时没有新信息，票跟我发言里说的走。"


def ai_speech(g, p, phase="发言", prev=None, prev2=None):
    """发言调用：返回 {text, emotion, read}；解析失败降级纯文本。few_shot 经 persona_blocks（D-06 单源）。
    v22（X22-01）：TWO_STAGE 开且 AI 常规发言 → 两阶段（大纲→正文）；否则旧单阶段。"""
    if _two_stage() and not p.human and phase == "发言":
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
