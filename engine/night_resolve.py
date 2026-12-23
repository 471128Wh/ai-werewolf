# -*- coding: utf-8 -*-
"""夜间结算：刀/验/毒/救/反伤/同守同救 → Death 列表。自 engine.night 拆出。"""
import re
from collections import Counter
import config
from engine.types import by_id
from engine.state import alive
from engine import emotion, ports, glog, schema, speech_rules, database, wolfplan, events
from engine.parse import parse_seat, negates, is_negated
from engine.records import Death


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
