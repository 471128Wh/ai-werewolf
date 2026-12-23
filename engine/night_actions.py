# -*- coding: utf-8 -*-
"""神职与特殊角色行动：守卫、预言家、女巫四函数、恐惧、摄梦、机械狼学习、石像鬼、守墓、通灵；目标选择 _pick_target。自 engine.night 拆出（结构分层）；门面 night.py 转出全部名字，对局行为零变化。"""
import re
from collections import Counter
import config
from engine.types import by_id
from engine.state import alive
from engine import emotion, ports, glog, schema, speech_rules, database, wolfplan, events
from engine.parse import parse_seat, negates, is_negated
from engine.records import Death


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
