# -*- coding: utf-8 -*-
"""夜间流程：按板子 night_order 驱动（封板 v2.5：板 1–5/7/8 预言家先于女巫；板 6 例外）。
机械狼/石像鬼互不知晓：不参与狼队频道与刀协商；女巫全程不可自救（P1-8）；同守同救则死。
v1.2 变更：
- A-02（G-10/Q-1）：删除 feared 死分支（守墓人/石像鬼/摄梦人/通灵师/机械狼与梦魇永不同板）
- C-02（F-13）：女巫被恐惧当夜仍知刀口（封板读法 A）——写 night_log"刀口告知"
- C-03（F-07）：强制行动解析失败重问一次，不再静默跳过
- C-01：座位号解析统一走 engine.parse.parse_seat
- V-03：无条件 ui_log 泄私门控
- D-08：人类知情狼可见本夜黑板摘要（对局中实时）
night_log 契约：刀/验/毒/守/救/学习/恐惧/摄梦/追刀/石像鬼查/通灵/学习验/守墓/刀口告知。
v21.0（P 组对齐返工）：P-02 否定统一；A-07 三函数拆分；A-02 Death 数据类。
v21.0 收口批（三-A）：1d-04 女巫拆四函数；1d-05 _agrees helper；1d-07 动词感知否定。
v21.0 snap-004 层 3–4：
- E-01#3：_pick_target 解析失败写入 eval_meta.invalid_targets[pid]（每失败一次计 1）
- G-03：刀口决策快照 kind="knife"（raw＝夜聊原文汇总、basis＝夜聊协商＋数据库画像）
- C-01 夜聊多轮自由对话（替代表单式分工）：≥3 轮，每轮每只 AI 狼就"刀谁/为什么/反驳谁"发言，
  发言带前文引用与刀口依据（E-02 database.basis_for 画像行），记录进 g["wolf_channel"]；人类知情狼全程可见（R-21-7）
- B-02：黑板与夜聊全文显示（去 50 字截断）
- D-05：夜聊发言经 speech_rules.check_speech 骨架校验（缺段/禁忌→记事件不重写）
v21.0 snap-004 包 16（收口）：_seer_action 改经 _pick_target(retries=2)；同修人类路径去缩进两处。
v22.0-snap-007（阶段 3）：
- 源文缺陷修复：_night_talk 末尾 viol 校验缩进移入 for w——每只狼的夜聊都经 check_speech（原只校验每轮最后一只狼）
- D22-10 狼队多槽计划：策略/悍跳位改由 wolfplan.pick_strategy／pick_jumper 计算（替换 state 的 rng.choice，随机策略＝0；state 初值作回退）；
  计划槽（knife/fear/jumper/strategy/frame/fake_gold）经 wolfplan.apply 写 g["wolf_plan"]（黑板渲染沿用 private._wolf_plan）
- D22-11 做局：frame{target,logic,via} 由 wolfplan.frame 计算；好人侧 cui_bono 在 wolfplan（day 侧消费第13包）
- X22-04 夜聊闲聊轮（T2-4 社交化）：CHAT_ROUNDS=1 非刀口话题；前文引用 PREV_KEEP×PREV_CHARS＝10×200 字；
  反应型人设（aggression≥REACTIVE_MIN）须引用前一位发言；黑板窗口按本夜全部轮次显示（R-21-7 全文）
- S22-03 事件接线：刀口/恐惧经 events.emit（kind knife/fear）；死亡事件由 settle 发（双轨不重复）
- E22-01（梦魇可恐范围 G-10）：条件项——待 Z-25 口径统一后销项，本包默认不做
金丝雀锚点（9 处，逐字不动）：actors 行／if not actors:／解药行前缀 if save_ok and knife and knife != witch.id and／
if guarded and saved:／if g["dreamer"] == tgt:／if cause == "双刀":／elif g["mech_guard_target"] == pt:／
"狼人" if ... else "好人"／camp = "狼人" if ... else "好人"。"""
import re
from collections import Counter
import config
from engine.types import by_id
from engine.state import alive
from engine import emotion, ports, glog, schema, speech_rules, database, wolfplan, events
from engine.parse import parse_seat, negates, is_negated
from engine.records import Death


from engine.night_actions import (  # noqa: F401  门面转出
    _count_invalid,
    _pick_target,
    _fear_action,
    _guard_action,
    _do_check,
    _gargoyle_action,
    _dream_action,
    _learn_action,
    _witch_action,
    _witch_feared_note,
    _witch_potion,
    _mech_learned_poison,
    _seer_action,
    _medium_action,
    _gravekeeper_action,
)
from engine.wolf_talk import (  # noqa: F401  门面转出
    TALK_ROUNDS,
    CHAT_ROUNDS,
    PREV_KEEP,
    PREV_CHARS,
    REACTIVE_MIN,
    CHAT_TEMPLATE,
    _knife_candidates,
    _parse_tactic,
    _affirmed,
    _disagrees,
    _agrees,
    _knife_basis,
    _reactive_line,
    _talk_prompt,
    _night_talk,
    _chat_round,
    _aggregate_knife,
    _render_blackboard,
    _wolf_round,
    _last_wolf_knife,
)
from engine.night_resolve import _resolve  # noqa: F401  门面转出


NIGHT_HANDLERS = {}


def run_night(g, comm):
    g["day"] += 1
    g["phase"] = "夜"
    n = g["day"]
    if not g["first_night_done"]:
        _notify_roles(g, comm)
        g["first_night_done"] = True
    if comm:
        comm.ui_log(f"── 第 {n} 夜 ──", "sys")
        comm.ui_log(speech_rules.judge_line("night_start"), "judge")  # D-05 法官台词
    emotion.decay(g)
    # 转存"昨晚"状态并清空临时键
    g["guard_last"] = g["guard_target"]
    g["dreamer_last"] = g["dreamer"]
    g["guard_target"] = None
    g["dreamer"] = None
    g["dream_twice"] = False
    g["_wolf_knife_prefs"] = []
    g["knife_second"] = None
    g["witch_save_target"] = None
    g["witch_poison_target"] = None
    g["poison_actor"] = None
    g["mech_guard_target"] = None
    g["mech_poison_target"] = None
    g["feared_tonight"] = None
    g["pending_deaths"] = []
    for act in config.BOARDS[g.board_id]["night_order"]:
        NIGHT_HANDLERS[act](g, comm)
    _resolve(g, comm)


def _notify_roles(g, comm):
    if not comm:
        return
    for p in g.players:
        if p.human:
            extra = "（你不知道队友是谁，队友也不知道你）" if p.role in config.SMALL_WOLF_ROLES else ""
            comm.ui_log(f"你的底牌：{p.role}{extra}")


for _name, _fn in [("guard", _guard_action), ("gargoyle", _gargoyle_action), ("dream", _dream_action), ("nightmare", _fear_action), ("wolf_knife", _wolf_round), ("witch", _witch_action), ("seer", _seer_action), ("medium", _medium_action), ("learn", _learn_action), ("gravekeeper", _gravekeeper_action)]:
    NIGHT_HANDLERS[_name] = _fn

