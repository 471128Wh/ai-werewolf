# -*- coding: utf-8 -*-
"""女巫用药（自 engine/night_actions.py 拆出）：_witch_action／_witch_feared_note／_witch_potion／_mech_learned_poison（机械狼习得用毒）。其余夜间行动留 night_actions.py；全部名字经 engine.night_actions 门面转出。"""
import re
from collections import Counter
import config
from engine.types import by_id
from engine.state import alive
from engine import emotion, ports, glog, schema, speech_rules, database, wolfplan, events
from engine.parse import parse_seat, negates, is_negated
from engine.records import Death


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
