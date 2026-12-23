# -*- coding: utf-8 -*-
"""私密小纸条（自 agents/prompts.py 拆出）：private_info／事实清单 _fact_sheet_text／夜间频道 channel_text／发言摘要 speech_digest／动态预算 dyn_budget／发言行 render_speech_row。系统核心提示、变体开关、稳定前缀、布局报表留 prompts.py；SLIM/_CORE/_variant 留门面，本模块经 *_fac() 调用时读；全部名字经 agents.prompts 门面转出。"""
from __future__ import annotations
import hashlib
import pathlib
import re
from collections import Counter
import config
from engine import meta, emotion, memory, recall, private, board, ledger, evidence, belief, logic, factions, reveal, wolfplan
from engine.state import known_wolves
from agents import persona as persona_blocks
_SLIM_DEFAULT = False  # A22-03 开关：默认 False＝旧路径 # 门面 SLIM 的副本：仅门面未加载时回退


def _slim_fac():
 """门面 agents.prompts 的 SLIM（门面里用 global 重绑）：调用时读门面，重绑后立刻生效。"""
 import sys
 return getattr(sys.modules.get("agents.prompts"), "SLIM", _SLIM_DEFAULT)




_SALIENCE = re.compile(r"(查杀|金水|报验|验了|票型|投了|归票|发言矛盾)")  # A22-03：含证据词的行降级时后置


DYN_CAP_SLIM = 6000  # A22-03：瘦身动态区 12K→6K


FACT_BUDGET = 500  # C22-03：事前清单渲染预算（字符）


def render_speech_row(s):
    """发言摘要行——speech 进提示词的唯一渲染出口。只渲染公开字段；performed 永不读取。"""
    emo = s.get("emotion_shown", "")
    emo_txt = f"[情绪:{emo}]" if emo and emo != "无" else ""
    return f"{s['pid']}号{emo_txt}: {str(s.get('text', ''))[:config.QUOTE_CHARS]}"


def dyn_budget() -> int:
    """A22-03：动态区预算——SLIM 关＝config.SPEECH_CTX_CHARS（旧路径）；开＝min(配置, 6K)。"""
    return min(int(config.SPEECH_CTX_CHARS), DYN_CAP_SLIM) if _slim_fac() else int(config.SPEECH_CTX_CHARS)


def speech_digest(g):
    """【近期发言】预算制（24/12000/600）。v22（A22-03）：预算经 dyn_budget()；SLIM 时降级顺序按 salience（无证据词且更旧的行先降）。"""
    cands = g["speeches"][-config.SPEECH_DIGEST_KEEP:]
    if not cands:
        return ""
    rows = [render_speech_row(s) for s in cands]
    budget = dyn_budget()
    total = sum(len(x) for x in rows)
    if _slim_fac():
        for i in sorted(range(len(rows)), key=lambda i: (bool(_SALIENCE.search(str(cands[i].get("text", "")))), i)):
            if total <= budget:
                break
            brief_i = f"{cands[i]['pid']}号: {str(cands[i].get('text', ''))[:40]}"
            total += len(brief_i) - len(rows[i])
            rows[i] = brief_i
    else:
        i = 0
        while total > budget and i < len(cands):
            brief_i = f"{cands[i]['pid']}号: {str(cands[i].get('text', ''))[:40]}"
            total += len(brief_i) - len(rows[i])
            rows[i] = brief_i
            i += 1
    while total > budget and len(rows) > 1:
        total -= len(rows.pop(0))
    return "\n".join(rows)


def channel_text(g):
    """狼队黑板渲染（R-21-7：全文，含夜聊轮次）。"""
    out = []
    for e in g["wolf_channel"][-10:]:
        who = "【协商】" if e.get("pid") == 0 else f"{e['pid']}号"
        rnd = f"(第{e['round']}轮)" if e.get("round") else ""
        out.append(f"{who}{rnd}：{e['text']}")
    return "\n".join(out)


def _fact_sheet_text(sheet: list, budget: int = FACT_BUDGET) -> str:
    """C22-03 事前清单渲染：eid｜天·座位·类别·值→目标；超预算截断。"""
    rows = [f"{f['eid']}｜D{f.get('day')}·{f['pid']}号·{f['kind']}·{f.get('value', '')}" + (f"→{f['target']}号" if f.get("target") is not None else "") for f in (sheet or [])]
    return "；".join(rows[-30:])[:budget]


def private_info(g, viewer):
    """私密信息区：只渲染该玩家应知信息——角色条目经 engine/private 注册表（A-04）。performed 永不读取。
    v22：追加认知层（公共板／事前清单／账本／怀疑菜单／派系／读法表／做局行／跳身份提示）——全部只读公开记录与该座位私密，不触他座私密。"""
    lines = [f"【你的底牌】{viewer.role}"]
    lines += private.render(g, viewer, ["teammates"])
    fb = meta.familiar_block(g, viewer)
    if fb:
        lines.append("【老朋友档案（跨局记忆，往事可自然引用但禁止编造；只作关注先验）】\n" + fb)
    reads = g["opponent_reads"].get(viewer.id, [])
    if reads:
        lines.append("【你的判读】" + "；".join(f"{r['target']}号{r['verdict']}" for r in reads[-5:]))
    lines.append(f"【当前情绪】{emotion.emotion_text(g, viewer)}")
    lines += private.render(g, viewer, private.rest_keys())
    if g["sheriff"]:
        lines.append(f"【警徽】本局警长是{g['sheriff']}号，其放逐票权1.5")
    if g.get("sheriff_call"):
        lines.append(f"【警长归票】警长已号召放逐{g['sheriff_call']}号——好人无查杀级反证必须跟票")
    vi = g["vote_intent"].get(viewer.id)
    if vi:
        lines.append(f"【你本轮发言的归票】{vi}号——投票必须与之一致，改票须新硬证据")
    cl = recall.claims_table(g)
    if cl:
        lines.append("【声明表】" + "；".join(cl[-8:]))
    fc = recall.fact_check(g)
    if fc:
        lines.append("【言行核对⚠️】" + "；".join(fc[-5:]))
    rb = recall.render_beliefs(g, viewer)
    if rb:
        lines.append(rb)
    lines.append("【五类私有记忆】\n" + memory.notebook_text(g, viewer))
    st = memory.speech_summary_table(g)
    if st:
        lines.append("【发言摘要表（引用唯一依据：引用报验/票型/身份必须与它一致）】\n" + st)
    # C22-06 二阶口径：他人对 viewer 的高信念（≥7/10）——只读 beliefs 表里"关于我"的条目
    _hi = sorted((int(h), v_) for h, tb in (g.beliefs or {}).items() if int(h) != viewer.id for t_, v_ in (tb or {}).items() if int(t_) == viewer.id and isinstance(v_, (int, float)) and v_ >= 7)
    if _hi:
        lines.append("【二阶口径（他眼里的我）】" + "；".join(f"{h}号认为我是狼（信念 {v_}/10）" for h, v_ in _hi))
    # ── v22 认知层接线（C22-01/02/03/04/05/07/08；D22-11）──
    bd = board.build(g)  # C22-01 公共信息板（纯公开记录）
    bl = board.render(bd, viewer.id)
    if bl:
        lines.append("【公共信息板（只含公开事实；引用报验/票型/身份以它为准）】\n" + bl)
    fs = _fact_sheet_text(evidence.fact_sheet(g))  # C22-03 事前清单
    if fs:
        lines.append("【可引用事实清单（事前；清单外＝猜测，不得当事实引用）】\n" + fs)
    led = ledger.build(g)  # C22-02 谎言账本
    cp = ledger.consistency_prompt(led, viewer.id)
    if cp:
        lines.append(cp)
    cn = ledger.contradiction_note(led, viewer.id, viewer.role)
    if cn:
        lines.append(cn)
    bm = belief.render(belief.top_menu(g, viewer, 3))  # C22-04 怀疑菜单
    if bm:
        lines.append("【怀疑菜单 Top3（先验；指认须本局证据）】\n" + bm)
    cls = factions.clusters(g)  # C22-07 派系
    fr = factions.render(cls, factions.faction_bias(g, viewer, cls))
    if fr:
        lines.append(fr)
    tgts = sorted({t for t, _, _ in belief.menu(g, viewer)} | set((g.get("recent_attacks") or {}).get(viewer.id, [])[-2:]))
    readings = [r for t in tgts for r in logic.generate(g, viewer, t, bd, led)]  # C22-05 读法表（仅 Top 可疑对象）
    lt = logic.render_table(readings)
    if lt:
        lines.append(lt)
    if viewer.role in config.WOLF_TEAM_ROLES:  # D22-11 做局行（仅知情狼）
        fl = wolfplan.frame_line(g, viewer)
        if fl:
            lines.append(fl)
    elif viewer.role in config.GOD_ROLE_NAMES:  # C22-08 揭示策略
        rv = reveal.reveal_decision(g, viewer, bd)
        if rv["reveal"]:
            lines.append(f"【跳身份提示】威胁度{rv['score']:.2f}（{'；'.join(rv['reasons'])}）——考虑亮身份把信息给出去")
    if viewer.role in config.WOLF_TEAM_ROLES and g["wolf_channel"]:
        lines.append("【狼队黑板】\n" + channel_text(g))
    sd = speech_digest(g)
    if sd:
        lines.append("【近期发言】\n" + sd)
    return "\n".join(lines)
