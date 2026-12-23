# -*- coding: utf-8 -*-
"""白天流程。顺序（封板 R3）：公布死讯 → 技能链→遗言(settle) → 警徽决策 → 竞选 → 发言定序 → 发言 → 警长归票 → 投票(PK)。
v21.0 snap-004 层 4（D-04 投票策略分层／B-02 全文显示／D-01 博弈提示）：
- D-04：_vote_layer(g, v, cands) -> ("归票"/"冲票"/"保票", hint)——警长归票在场且候选内→归票；vote_intent 与归票冲突→冲票；
  被攻击/狼队友被投→保票；标签进 AI 提示、写 eval_meta.vote_layers[pid]（三种行为可区分）
- B-02：发言/PK/警上/遗言 ui_log 去 [:60]/[:80] 截断——全文显示
- D-01：投票提示附带用药博弈提醒（女巫局：狼可能诈药）
v22.0-snap-007（阶段 6）：
- Z-14：_check_vote_reason 人类分支 raw2 初始化（comm=None 不再 NameError）
- Z-39＋Z-16＋Z-17：警徽流接线——预言家肯定跳身份（parse.affirmed，否定句不触发）100% 给警徽流，文本过 _polish_speech 四闸
- Z-21（重验通过）：放逐平票→PK 发言→重投（块在 for 循环层）
- Z-22：人类三次无效投票输入→计违规＋告知（不静默丢票）；警长票同口径
- Z-61（新立项·〇-3#7 重验发现）：_try_duel 决斗到好人——骑士以死谢罪白天继续（原为不可达段，覆盖批删除后行为与规则卡相反）
- D22-01：learning.vote_weights 接入投票提示（提示层，不进计票）＋写 eval_meta.vote_weights
- D22-11：好人侧 cui bono（wolfplan.cui_bono）进投票提示
- C22-02/C22-03：_polish_speech 第⑤闸——证据链无绑定标猜测（记事件降权）；AI 与既有声明自相矛盾按一致性提醒重写一次
- S22-03：speech/vote/election/detonate 经 events.emit（模块别名 evt——本文件 _detonate 局部变量名 events 为既有写点）
- Z-04：_vote_layer 归票分支排除被归票者本人；保票＝被归票者恒保票（原第三分支恒近真）
金丝雀锚点（6 处，逐字不动）。"""
import re
from collections import Counter
import config
from engine.types import Game, Player, by_id
from engine.state import alive, check_win
from engine import emotion, memory, ports, glog, schema, speech_rules, persona, learning, ledger, evidence, wolfplan, badgeflow
from engine import events as evt
from engine.parse import parse_seat, is_negated, negates, affirmed
from engine.records import Vote


from engine.day_speech import (  # noqa: F401  门面转出
    soft_truncate,
    _last_words,
    _idiot_speech,
    _speech_order,
    _rewrite_once,
    _ledger_gate,
    _polish_speech,
    _maybe_badge_flow,
)
from engine.exile import (  # noqa: F401  门面转出
    EVIDENCE,
    GRUDGE_PHRASES,
    _try_duel,
    _try_detonate,
    _detonate,
    _tally,
    _vote_layer,
    _collect_ballots,
    _check_vote_reason,
    _tally_and_record,
    _pk_speeches,
    _vote_round,
    _finish_exile,
)
from engine.election import (  # noqa: F401  门面转出
    _sheriff_call,
    _election_resume,
    _election_runup,
    _election_speeches,
    _election_withdraw,
    _election_ballots,
    _can_vote_sheriff,
    _election_pk_speeches,
    _election_vote,
    _sheriff_election,
)

def run_day(g, comm):
    g["phase"] = "白天"
    g["day_ended"] = False
    g["sheriff_call"] = None
    n = g["day"]
    if comm:
        comm.ui_log(f"── 第 {n} 天 ──", "sys")
    todays = [d for d in g.deaths if d["day"] == n]
    if comm:
        if todays:
            for d in todays:
                comm.ui_log(f"天亮了，{d['pid']}号倒牌", "evt")
        else:
            comm.ui_log("天亮了，昨夜平安夜", "evt")
        comm.ui_log(speech_rules.judge_line("day_start"), "judge")
    from engine import settle, badge
    settle.settle_chain(g, comm, g["pending_deaths"], scene="dawn")
    g["pending_deaths"] = []
    if check_win(g):
        return
    badge.badge_sweep(g, comm)
    if not g["sheriff_election_done"]:
        _sheriff_election(g, comm)
    if check_win(g) or g["day_ended"]:
        return
    if g["sheriff"] is not None and by_id(g, g["sheriff"]).alive and todays:
        sher = by_id(g, g["sheriff"])
        if sher.human:
            raw = comm.human_speech("警长：今天发言方向？回 左 或 右：") if comm else "右"
            g["speech_dir"] = "左" if "左" in raw else "右"
        else:
            a = ports.ask_decide(g, sher, "speech_dir", extra_task="你是警长：选择今天发言方向（左=死者小号方向 / 右=大号方向）。只回：左 或 右。", temperature=0.3, max_tokens=5)
            g["speech_dir"] = "左" if "左" in str(a.get("content") or "") else "右"
    _speech_round(g, comm)
    if check_win(g) or g["day_ended"]:
        return
    _vote_round(g, comm)
    if check_win(g):
        return
    badge.badge_sweep(g, comm)
def _speech_round(g, comm):
    order = _speech_order(g)
    prev = prev2 = None
    for pid in order:
        if g["day_ended"] or check_win(g):
            return
        p = by_id(g, pid)
        if not p.alive:
            continue
        if _try_duel(g, comm, p):
            return
        if g["day_ended"]:
            return
        if p.role in config.DETONATE_ROLES and _try_detonate(g, comm, p):
            return
        if p.human:
            txt = comm.human_speech("轮到你发言：") if comm else ""
            speech = {"text": txt}
        else:
            speech = ports.ask_speech(g, p, "发言", prev=prev, prev2=prev2)
        raw_text = speech.get("text") or ""
        speech = _polish_speech(g, p, speech, comm)
        txt = speech.get("text", "")
        if not txt:
            continue
        g["speeches"].append({"day": g["day"], "pid": p.id, "text": txt, "tag": "发言"})
        ports.tag_emotion(g, p.id, speech.get("emotion"))
        er = speech.get("read")
        if er:
            ports.store_read(g, p, er)
        glog.log_decision(g, "speech", p.id, basis="发言", raw=raw_text, parsed=txt[:120], state=glog.snapshot_state(g, p))
        emotion.on_speech_attacks(g, p.id, txt)
        evt.emit(g, "speech", p.id)
        _maybe_badge_flow(g, comm, p, txt)  # Z-39：肯定跳身份→警徽流（过四闸）
        prev2, prev = prev, txt
        if comm:
            comm.ui_log(f"{p.id}号：{txt}", "ai")  # B-02 全文
    _sheriff_call(g, comm)

