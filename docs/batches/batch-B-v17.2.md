好——批次 B（v17.2）：记忆闭环复活，开工。
设计原则：不动任何已被测试锁死的代码（meta.py 的恩怨方向、封顶、衰减一个字不改），所有新逻辑放进一个新文件，接线只有 4 处小插入。前置提醒：批次 A 的补丁必须先应用——fact_check 要读 g.votes，P0-2 没修的话白天投票先崩，轮不到记忆出场。
一、新文件 engine/recall.py（记忆闭环主模块，全文）
# -*- coding: utf-8 -*-
"""记忆闭环（批次 B / v17.2）：让"写了没人读"的信念活过来，并给 AI 一个公开事实对账本。
四件事：
  render_beliefs(g, viewer)        — g.beliefs（跨局恩怨+局内判断）→ 宪法口吻提示词
  update_beliefs(g, viewer, deltas) — 消费 AI 输出的 belief_deltas（校验/夹紧/写理由，仅本局）
  claims_of / claims_table          — 从公开发言解析"自称身份 / 报查验"
  fact_check(g)                    — 公开事实对账：对跳、言行不一（顾问性提示，不进判定）
红线：只用公开信息（votes / speeches / deaths）。
绝不碰 night_log（刀口）、wolf_channel（狼队黑板）、他人 opponent_reads（私有判读）。"""
import re
from engine.state import alive, by_id
# ── 偏置护栏（宪法：历史只是先验，不是判决）──
DELTA_CAP = 2    # 单轮增量上限
BIAS_FLOOR = 3   # 总偏置下限（中性 5 - 2）
BIAS_CEIL = 7    # 总偏置上限（中性 5 + 2；跨局恩怨另有封顶 6，见 meta.apply_meta_to_beliefs）
_POS_TAIL = "旧怨/怀疑只是先验：先听他发言，要指认必须拿本局证据"
_NEG_TAIL = "好感只是先验：不因旧好感放松本局审查"
# ── 公开发言解析 ──
_ROLE_PAT = re.compile(r"我(?:才)?(?:真正)?是(?:真)?(预言家|女巫|猎人|守卫|白痴|骑士|村民|平民|机械狼|狼人)")
_CHECK_PAT = re.compile(r"(?:验|查)(?:了|过)?\s*(\d{1,2})\s*号[，、\s]*(?:是)?[，、\s]*(金水|查杀|好人|狼|平民)")
_SELF_VOTE_PAT = re.compile(r"我[^。！？\n]{0,8}?(?:投|票给|票投)\s*(\d{1,2})\s*号")
_CHECK_NORM = {"好人": "金水", "狼": "查杀"}
def _negated(prefix: str) -> bool:
    return any(ch in prefix for ch in "不没别未")
def claims_of(g, pid):
    """某玩家全部公开声称：[(day, kind, detail)]，kind ∈ {自称, 查验}。只读公开发言。"""
    out, seen = [], set()
    for s in g["speeches"]:
        if s.get("pid") != pid:
            continue
        text = s.get("text") or ""
        day = s.get("day", 0)
        for m in _ROLE_PAT.finditer(text):
            item = (day, "自称", m.group(1))
            if item not in seen:
                seen.add(item)
                out.append(item)
        for m in _CHECK_PAT.finditer(text):
            val = _CHECK_NORM.get(m.group(2), m.group(2))
            item = (day, "查验", f"{m.group(1)}号{val}")
            if item not in seen:
                seen.add(item)
                out.append(item)
    return out
def claims_table(g):
    """存活玩家的公开声称一览（进提示词）。"""
    rows = []
    for p in alive(g):
        items = claims_of(g, p.id)
        if not items:
            continue
        role_days, checks = {}, []
        for day, kind, det in items:
            if kind == "自称":
                role_days.setdefault(det, day)
            else:
                checks.append((day, det))
        checks = list(dict.fromkeys(checks))[-3:]
        segs = [f"第{day}天起自称{role}" for role, day in sorted(role_days.items(), key=lambda x: x[1])]
        segs += [f"第{day}天报{det}" for day, det in checks]
        rows.append(f"{p.id}号：" + "；".join(segs))
    return "\n".join(rows)
def fact_check(g):
    """公开事实对账（顾问性提示）：①对跳 ②说投X实际投Y。"""
    notes = []
    # ① 对跳：≥2 个存活玩家自称同一唯一神职
    by_role = {}
    for p in alive(g):
        for day, kind, det in claims_of(g, p.id):
            if kind == "自称" and det in ("预言家", "女巫", "猎人", "守卫"):
                by_role.setdefault(det, set()).add(p.id)
    for role, ids in by_role.items():
        if len(ids) >= 2:
            notes.append(f"{role}对跳：{'、'.join(f'{i}号' for i in sorted(ids))}都自称{role}，至多一人是真的")
    # ② 言行不一：白天说投 X，实际票投 Y（只查放逐投票）
    for v in g.votes:
        if v.get("kind") != "放逐":
            continue
        day, ballots = v.get("day"), v.get("ballots") or {}
        for s in g["speeches"]:
            if s.get("day") != day or s.get("tag") != "发言":
                continue
            actual = ballots.get(s.get("pid"))
            if actual is None:
                continue
            for m in _SELF_VOTE_PAT.finditer(s.get("text") or ""):
                if _negated(m.group(0)):
                    continue
                said = int(m.group(1))
                if said != actual:
                    notes.append(f"{s['pid']}号第{day}天说投{said}号，实际票投了{actual}号——言行不一，重点审查")
                    break
    return list(dict.fromkeys(notes))
def render_beliefs(g, viewer):
    """g.beliefs → 提示词文本。宪法口吻：只决定'先关注谁'，绝不说'谁就是狼'。"""
    rows = []
    for tid, val in sorted((g.beliefs.get(viewer.id) or {}).items()):
        tgt = by_id(g, tid)
        if tgt is None or not tgt.alive or tid == viewer.id:
            continue
        bias = val - 5
        if bias == 0:
            continue
        reason = (g.belief_reasons.get(viewer.id) or {}).get(tid, "")
        tail = _POS_TAIL if bias > 0 else _NEG_TAIL
        rows.append(f"{tid}号（{reason or '有先验'}）：{tail}")
    return "\n".join(rows)
def update_beliefs(g, viewer, deltas):
    """消费 belief_deltas。校验：目标是存活他人；单轮增量夹 ±2；总偏置夹 [3,7]。
    只改本局 g.beliefs / g.belief_reasons，不落盘（档案恩怨只由 record_game 按规则写）。"""
    if not isinstance(deltas, list):
        return 0
    cur = g.beliefs.setdefault(viewer.id, {})
    res = g.belief_reasons.setdefault(viewer.id, {})
    applied = 0
    for d in deltas:
        if not isinstance(d, dict):
            continue
        try:
            tid = int(d.get("target"))
            delta = int(d.get("delta", 0))
        except (TypeError, ValueError):
            continue
        tgt = by_id(g, tid)
        if tgt is None or tid == viewer.id or not tgt.alive:
            continue
        delta = max(-DELTA_CAP, min(DELTA_CAP, delta))
        if delta == 0:
            continue
        old = cur.get(tid, 5)
        new = max(BIAS_FLOOR, min(BIAS_CEIL, old + delta))
        if new == old:
            continue
        cur[tid] = new
        why = str(d.get("why") or "").strip()[:36]
        note = f"本局：{why}" if why else f"本局判断（{new - 5:+d}）"
        parts = [x for x in (res.get(tid) or "").split("；") if x]
        parts.append(note)
        res[tid] = "；".join(parts[-2:])  # 只留最近两段理由
        applied += 1
    return applied
def absorb(g, p, out):
    """发言解析后调用：把 belief_deltas 落进记忆。返回应用条数。"""
    if not isinstance(out, dict):
        return 0
    deltas = out.get("belief_deltas")
    if not isinstance(deltas, list) or not deltas:
        return 0
    applied = update_beliefs(g, p, deltas)
    em = g.setdefault("eval_meta", {})
    em["belief_updates"] = em.get("belief_updates", 0) + applied
    em["belief_rejects"] = em.get("belief_rejects", 0) + max(0, len(deltas) - applied)
    return applied
二、四处接线（都很小）
① engine/day.py — _speech_round 里，a = decisions.ai_speech(...) 这行之后插入：
            from engine import recall
            recall.absorb(g, p, a)  # 批次 B：belief_deltas 落进记忆
② agents/prompts.py — private_info 里，fam = meta.familiar_block(...) 那段之后、return 之前插入：
    # ── 批次 B：记忆闭环（先验渲染 + 公开声称 + 言行核对）──
    from engine import recall
    _bel = recall.render_beliefs(g, viewer)
    if _bel:
        lines.append("【先验·旧怨与局内判断】\n" + _bel)
    _cl = recall.claims_table(g)
    if _cl:
        lines.append("【公开声称一览】\n" + _cl)
    _fc = recall.fact_check(g)
    if _fc:
        lines.append("【言行核对·公开事实】\n" + "\n".join(_fc))
（若你 private_info 里的列表变量不叫 lines，按实际名改；贴给我一眼就能对。）
③ agents/decisions.py — _parse_speech 加 belief_deltas 透传（在你的版本 return 前加一行即可；下面是完整参考版）：
def _parse_speech(raw):
    m = re.search(r"\{.*\}", raw, re.S)
    if m:
        try:
            o = json.loads(m.group(0))
            return {"text": str(o.get("text") or o.get("content") or "")[:400],
                    "emotion": o.get("emotion"), "read": o.get("read"),
                    "belief_deltas": o.get("belief_deltas") if isinstance(o.get("belief_deltas"), list) else []}
        except Exception:
            pass
    return {"text": raw.strip()[:400], "emotion": None, "read": None, "belief_deltas": []}
④ agents/decisions.py — ai_speech 里 JSON 格式说明处（含 "read" 字段的那段文本）追加一行：
可附 "belief_deltas": [{"target": 座位号, "delta": -2到2的整数, "why": "一句理由"}]——本轮你对某座位判断的变化，可为空数组。
三、tests/test_recall.py（新文件，全文）
# -*- coding: utf-8 -*-
"""批次 B 记忆闭环测试：delta 校验 / 宪法口吻渲染 / 声称解析 / 言行核对。不依赖 LLM。"""
from engine import recall, state
def _game():
    return state.new_game(human_seat=None, rotation_seed=1)
def test_update_clamps_and_rejects():
    g = _game()
    p = g.players[0]
    others = [q for q in g.players if q.id != p.id]
    t1, t2 = others[0], others[1]
    assert recall.update_beliefs(g, p, [{"target": t1.id, "delta": 5, "why": "x"}]) == 1  # 夹到 +2
    assert g.beliefs[p.id][t1.id] == 7
    assert recall.update_beliefs(g, p, [{"target": p.id, "delta": 1}]) == 0   # 自己拒收
    assert recall.update_beliefs(g, p, [{"target": 99, "delta": 1}]) == 0    # 不存在拒收
    assert recall.update_beliefs(g, p, [{"target": t1.id, "delta": 1}]) == 0  # 顶到上限不再加
    assert g.beliefs[p.id][t1.id] == 7
    assert recall.update_beliefs(g, p, [{"target": t2.id, "delta": -1, "why": "替人说话"}]) == 1
    assert g.beliefs[p.id][t2.id] == 4
def test_render_is_constitutional():
    g = _game()
    p, t = g.players[0], g.players[1]
    g.beliefs[p.id][t.id] = 6
    g.belief_reasons[p.id][t.id] = "第3局投票放逐我"
    txt = recall.render_beliefs(g, p)
    assert f"{t.id}号" in txt
    assert "先验" in txt          # 宪法口吻
    assert "是狼" not in txt      # 不得下结论
def test_claims_and_fact_check():
    g = _game()
    p = g.players[2]
    g["speeches"].append({"day": 1, "pid": p.id, "text": "我是预言家，昨晚验了5号金水", "tag": "发言"})
    items = recall.claims_of(g, p.id)
    assert (1, "自称", "预言家") in items
    assert any(k == "查验" and "5号金水" in d for _, k, d in items)
    q = g.players[3]
    g["speeches"].append({"day": 1, "pid": q.id, "text": "我这轮投2号", "tag": "发言"})
    g.votes.append({"day": 1, "kind": "放逐", "ballots": {q.id: 4}, "tally": "4号"})
    assert any("言行不一" in n for n in recall.fact_check(g))
    r = g.players[4]
    g["speeches"].append({"day": 2, "pid": r.id, "text": "我才是真预言家，验了7号查杀", "tag": "发言"})
    assert any("对跳" in n for n in recall.fact_check(g))
四、scripts/mutation_check.py — MUTATIONS 列表末尾追加 3 条
    # ── 批次 B：记忆闭环（v17.2）──
    ("engine/recall.py", "BIAS_CEIL = 7", "BIAS_CEIL = 9",
     "局内偏置上限失效", ["tests/test_recall.py"]),
    ("engine/recall.py", '_POS_TAIL = "旧怨/怀疑只是先验：先听他发言，要指认必须拿本局证据"',
     '_POS_TAIL = "他就是狼，归票投他"', "先验口吻变结论（宪法红线）", ["tests/test_recall.py"]),
    ("engine/recall.py", "if said != actual:", "if False:",
     "言行核对失效", ["tests/test_recall.py"]),
五、HANDOFF.md 追加 + ASSETS.md 勾选
## 6. v17.2 批次 B（记忆闭环）变更记录
- 新增 engine/recall.py：render_beliefs / update_beliefs / claims_of / claims_table / fact_check / absorb
- 接线 4 处：day._speech_round（absorb）、prompts.private_info（三块渲染）、
  decisions._parse_speech（belief_deltas 透传）、decisions.ai_speech（格式说明加字段）
- 三条设计决定：①局内 delta 不落盘——档案恩怨只由 record_game 按规则写，防反馈循环
  ②局内总偏置夹 [3,7]，跨局封顶 6 不动 ③声称解析是正则版，结构化 claims 输出列 B2.5 升级项
- 测试：tests/test_recall.py 3 个；金丝雀 +3（共 16 条）
- 已知边界：正则声称解析有漏检/误检，fact_check 只做顾问提示，不进判定、不进评分
ASSETS.md 里勾掉：- [x] fact_check/claims（正则版）、- [x] belief_deltas 消费。其余不动。
六、这批解决了什么、没解决什么
解决：①数值信念终于被读——g.beliefs 渲染进每轮提示词，AI 眼里有旧怨；②判断落地——belief_deltas 每轮写回信念表，AI 下一轮还记得自己怀疑谁、为什么；③公开对账——谁自称过什么、谁说投A实际投B，AI 不用再脑记，提示词直接喂给它。宪法护栏：所有先验文案强制“先听发言+本局证据”口吻，静态测试扫“是狼”字样，金丝雀锁口吻。
没解决（记在 HANDOFF）：结构化 claims 输出（B2.5）、strip_meta 接线（文风统计前剥离）、REVIEW 配置双份漂移。警徽系统（批次 C）不动。
下一批两个选项：C 警徽系统（1.5 票权+徽章传递+竞选 PK，规则完整性）或 B2.5（结构化 claims + strip_meta + 顺手修 REVIEW 双份配置）。我建议 C——规则层缺口比精修更影响观感，B2.5 可以塞进 C 的批次一起发。你定，或者先把手头的批次 A+B 贴完，跑一次 python -m pytest tests/ -q 看全绿再说。