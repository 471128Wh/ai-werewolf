# -*- coding: utf-8 -*-
"""无源件补写（v3.15 M-02）｜契约来源：消费方 day.py／night.py＋测试（test_settle 8 例／test_boards／test_structure AST）。
结算链：死讯落地 → 遗言（lw）→ 技能链（猎人／狼王枪）→ 胜负穿插 → 夜死情绪（dawn）。
契约：settle_chain(g, comm, events, scene="dawn"|"exile") -> [(p, e)]；同 (pid,cause) 幂等只落一次；
抑制白名单行 `if cause not in config.GUN_OK_CAUSES and cause != "双刀":`；天亮枪伤免疫行 `if cause not in ("夜刀", "双刀", "毒杀", "枪杀"):`；
`if check_win(g):` 胜负穿插；settled 追加语句全文件恰 1 处且宿主在 while 内；_immune(g, p, "枪杀", "dawn") 仅梦游者 True、exile 恒 False；
免疫日志仅 .human 写 comm；decide_gun_target 裸号可解析、"不开枪X号／我拒绝开枪X号／压枪"→None；决斗死因不放枪；is_last_wolf(g, pid)。
v22.0-snap-007（阶段 4）：
- S22-03：死亡（death）／免疫（immune）／枪口（shot）经 events.emit 落事件列——fold 与 settle_chain 双轨，默认旧路径不变
- X22-05 遗言体系：LAST_WORDS_TEMPLATE 按场景（首夜刀／放逐／自爆指刀／枪口）＋last_words_task(scene)；X22-02/Z-56：last_words_rule 与 gun 法官台词经 speech_rules.judge_line 照念进提示
- R22-01：GUN_OK／死因以 data/boards/spec.yaml 为源（engine/rules），config 常量行保留为回退——spec 在场时 gun_ok_causes() 与之同值
- E22-01（梦魇可恐范围）：条件项——待 Z-25 口径统一后销项，本包默认不做"""
from __future__ import annotations
import config
from engine.types import by_id
from engine.state import check_win
from engine import ports, glog, events, speech_rules
from engine.parse import parse_seat, is_negated, negates
from engine.records import Death
GUNNERS = ("猎人", "狼王")
LAST_WORDS_TEMPLATE = {
    "dawn": "首夜被刀：只说没说完的事——身份判断、刀口线索、归票建议。",
    "exile": "被放逐：交代身份判断、可核实的信息、票或技能交给谁。",
    "detonate": "自爆指刀：指认一名好人位并给理由（仅狼视角）。",
    "gun": "枪口遗言：一句话说明带走理由。",
}
def last_words_task(scene: str = "dawn") -> str:
    """X22-05 遗言任务：模板（按场景）＋法官台词 last_words_rule（X22-02/Z-56，settle 到场后接线）。输入：场景；输出：任务串；不抛。"""
    rule = speech_rules.judge_line("last_words_rule")
    return LAST_WORDS_TEMPLATE.get(scene, LAST_WORDS_TEMPLATE["exile"]) + (f"（{rule}）" if rule else "")
def decide_gun_target(g, comm, p) -> int | None:
    """枪口决策（F-12 裸号可解析；P-02 否定→压枪）。输入：g、comm、持枪者；输出：座位号或 None；不抛。"""
    cands = [q.id for q in g.players if q.alive and q.id != p.id]
    if not cands:
        return None
    judge = speech_rules.judge_line("gun")  # X22-02：法官台词进提示
    if p.human:
        raw = comm.human_speech(f"{judge}你出局了，是否开枪？候选{cands}（回 X号 或 压枪）：") if comm else ""
    else:
        a = ports.ask_decide(g, p, "gun", extra_task=f"{judge}你出局了，可开枪带走一人。候选{cands}。只回：X号 或 压枪。", temperature=0.3, max_tokens=20)
        raw = str((a or {}).get("content") or "")
    if not raw.strip() or is_negated(raw, "开枪") or negates(raw, "开枪"):
        return None
    t = parse_seat(raw, cands)
    return t if t in cands else None
def _immune(g, p, cause, scene) -> bool:
    """天亮免疫：仅 dawn 场景、仅夜间归属死因（spec night_attribution 同值）、仅梦游者（N-7 硬约束④）。"""
    if scene != "dawn":
        return False
    if cause not in ("夜刀", "双刀", "毒杀", "枪杀"):
        return False
    return g.get("dreamer") == p.id
def _last_words(g, comm, p, scene="dawn") -> None:
    """遗言：人类 comm 通道；AI 经 ports.ask_decide(last_words)。任务按场景模板（X22-05）。写 g["speeches"] tag=遗言。"""
    task = last_words_task("dawn" if scene == "dawn" else "exile")
    if p.human:
        txt = comm.human_speech(f"你出局了，请留遗言。{task} 只说没说完的事：") if comm else ""
    else:
        a = ports.ask_decide(g, p, "last_words", extra_task=task + "不写复盘小作文。只回遗言正文。", temperature=0.8, max_tokens=400)
        txt = str((a or {}).get("content") or "")
    if txt:
        g["speeches"].append({"day": g["day"], "pid": p.id, "text": txt, "tag": "遗言"})
    if comm:
        comm.ui_log(f"{p.id}号遗言：{txt}", "ai")
def is_last_wolf(g, pid) -> bool:
    """pid 之外再无存活狼（任何狼角色）——自爆遗言判定用。"""
    return not any(q.alive and q.id != pid and q.role in config.WOLF_ROLE_NAMES for q in g.players)
def settle_chain(g, comm, events_in, scene="dawn") -> list:
    """结算链。输入：g、comm、事件列表 [{pid, cause, lw, actor}]、场景；输出：已结算 [(p, e)]；不抛。"""
    settled: list = []
    seen: set = set()
    queue = [dict(e) for e in (events_in or [])]
    while queue:
        e = queue.pop(0)
        p = by_id(g, e["pid"])
        cause = e.get("cause", "?")
        if (p.id, cause) in seen:
            continue
        seen.add((p.id, cause))
        if _immune(g, p, cause, scene):
            if p.human and comm:
                comm.ui_log(f"{p.id}号梦游者免疫（{cause}）", "evt")
            glog.log_event(g, "immune", p.id, cause=cause, scene=scene)
            events.emit(g, "immune", p.id, cause=cause)  # S22-03
            continue
        if not any(d["pid"] == p.id and d["cause"] == cause for d in g.deaths):
            p.alive = False
            g.deaths.append(Death(day=g["day"], pid=p.id, cause=cause, role=p.role, actor=e.get("actor")))
        if e.get("lw"):
            _last_words(g, comm, p, scene)
        settled.append((p, e))
        events.emit(g, "death", p.id, cause=cause)  # S22-03：与 g.deaths 双轨
        events.emit(g, "settle", p.id, cause=cause) # S22-03：settle 类计数与结算链一致
        if check_win(g):
            break
        if p.role not in GUNNERS:
            continue
        if cause not in config.GUN_OK_CAUSES and cause != "双刀":
            continue
        tgt = decide_gun_target(g, comm, p)
        if tgt is None:
            continue
        if comm:
            comm.ui_log(f"🔫 {p.id}号开枪带走 {tgt}号", "evt")
        events.emit(g, "shot", p.id, target=tgt)  # S22-03
        queue.append({"pid": tgt, "cause": "枪杀", "lw": False, "actor": p.id})
    if scene == "dawn" and settled:
        from engine import emotion
        emotion.on_night_deaths(g, [q for q, _ in settled])
    return settled
