# -*- coding: utf-8 -*-
"""九维硬指标（E-01，v21.0 snap-004 层 3）：9/9 真算。
维度：info 查验产出／logic 投票命中／speech 发言结构／mind 读心／tactic 刀口／team 协作／rules 规则／lead 带队／adapt 应变。
四维公式（纯函数、零 LLM；缺数据→50；clamp [0,100]）：
- speech_score：发言长度适配 40%＋三段式合规 40%（按句末标点计段恰 3 段，与 D-05 骨架同口径）＋禁数值 20%
- team_score：知情狼＝参与集体刀口比例；互不知晓者→50（不适用）；好人＝跟警长归票率（无归票→50）
- rules_score：100 − 15×schema 拒绝事件数（glog events，actor 维度）；发言含禁数值每条再扣 10；无发言且无事件→50
- adapt_score：警长归票变更后的跟随率（无变更→50）
- lead_score：跟票率（follow_rate）＋公开指认目标数加成（emotion._attack_targets 复用，E-01#4）
GameArchive 扩字段（E-01#1）：eval_meta／wolf_tactic_log／knife_results／phrase_counts／wolf_plan／snapshots／events——build_archive 同步拷贝；
旧存档缺字段→各函数缺数据→50。invalid_targets 由 night._pick_target 写 eval_meta（包 10 接线），counters() 读取（E-01#3）。
combined 权重 0.6/0.4 不变（aggregate.finalize；E-01#5）。
v22.0-snap-007（阶段 7）：
- C22-02：claim_conflicts（身份声明冲突／同目标查验前后不一／票型承诺与实际票不符）进 speech_score——每次矛盾扣 10；无矛盾时与基线公式同值。
- C22-03：groundedness_dim——引用他人票型/报验在档案记录里的可回溯比例（无引用→50 缺数据）。
- C22-05：logic_quality_dim（档案层代理）——证据引用占比×(1−"两边都说"占比)；读法表本体在 engine/logic（第12包）。
- Z-54（F-01 警选参与度）：election_participation -> {ran, votes}；消费端在 review.render_report 明细行。
- Z-20/Z-47：template_score 模板化指标——同座位公开发言雷同度，count−1 口径（首次出现不计重复）；"两同一异"＝1 次重复。
- E-01 扩展维（extra_dims）独立于九维：hard_scores 仍恰 9 键（test_e01 九维断言不变）；旧存档缺字段→默认空→复盘时重算。"""
from __future__ import annotations
import re
from collections import Counter
import config
from dataclasses import dataclass, field
from engine import glog, emotion
from engine.scoring_dims import _PUBLIC_TAGS, _EVIDENCE_W, _BOTH_SIDES, _clamp, _segments, _BANNED, _my_speeches, _public_speeches, _as_dict, _my_claims, claim_conflicts, speech_score, groundedness_dim, logic_quality_dim, template_score, election_participation, extra_dims_of  # noqa: F401 门面转出


@dataclass
class GameArchive:
    winner: str | None
    players: list = field(default_factory=list)  # [{pid,persona,role,human}]
    deaths: list = field(default_factory=list)
    votes: list = field(default_factory=list)
    speeches: list = field(default_factory=list)
    reads: dict = field(default_factory=dict)
    night_log: list = field(default_factory=list)
    eval_meta: dict = field(default_factory=dict)  # E-01#1：invalid_targets / vote_violations 等
    wolf_tactic_log: list = field(default_factory=list)
    knife_results: list = field(default_factory=list)
    phrase_counts: dict = field(default_factory=dict)
    wolf_plan: dict | None = None
    snapshots: list = field(default_factory=list)  # G-03：决策快照
    events: list = field(default_factory=list)  # G-03：事件（schema_reject 等）
    extra_dims: dict = field(default_factory=dict)  # v22：E-01 扩展维 {pid: {template, logic_quality, groundedness, election}}


def build_archive(g) -> GameArchive:
    """对局 → 档案；E-01 扩字段与 G-03 快照/事件同步入档（旧存档缺字段＝默认空→50）。v22：入档时算扩展维。"""
    a = GameArchive(
        winner=g.winner,
        players=[{"pid": p.id, "persona": (g.personas.get(p.id) or {}).get("name", p.name), "role": p.role, "human": p.human} for p in g.players],
        deaths=list(g.deaths), votes=list(g.votes), speeches=list(g["speeches"]),
        reads=dict(g["opponent_reads"]), night_log=list(g["night_log"]),
        eval_meta=dict(g.get("eval_meta") or {}),
        wolf_tactic_log=list(g.get("wolf_tactic_log") or []),
        knife_results=list(g.get("knife_results") or []), phrase_counts=dict(g.get("phrase_counts") or {}),
        wolf_plan=dict(g["wolf_plan"]) if isinstance(g.get("wolf_plan"), dict) else None)
    glog.attach(a, g)
    a.extra_dims = extra_dims_of(a)
    return a


def role_of(a, pid):
    return next((p["role"] for p in a.players if p["pid"] == pid), "?")


def is_ai(a, pid):
    return not next((p["human"] for p in a.players if p["pid"] == pid), True)


def team_score(a, pid) -> float:
    """协作维度：知情狼＝参与集体刀口比例；互不知晓者→50；好人＝跟警长归票率；无数据→50。"""
    role = role_of(a, pid)
    knives = [e for e in a.night_log if e.get("kind") == "刀"]
    if role in config.WOLF_ROLE_NAMES and role not in config.SMALL_WOLF_ROLES:
        if not knives:
            return 50.0
        mine = sum(1 for e in knives if pid in (e.get("by") or []))
        return _clamp(100.0 * mine / len(knives))
    if role in config.SMALL_WOLF_ROLES:
        return 50.0  # 不参与集体刀——不适用
    calls = [v for v in a.votes if v.get("kind") == "放逐" and v.get("call") and pid in (v.get("ballots") or {})]
    if not calls:
        return 50.0
    return _clamp(100.0 * sum((v.get("ballots") or {}).get(pid) == v["call"] for v in calls) / len(calls))


def rules_score(a, pid) -> float:
    """规则维度：100 − 15×schema 拒绝事件 − 10×含禁数值发言；无发言且无事件→50（缺数据）。"""
    rejects = sum(1 for e in a.events if e.get("kind") == "schema_reject" and e.get("actor") == pid)
    texts = [str(s.get("text") or "") for s in _my_speeches(a, pid)]
    if not texts and not rejects:
        return 50.0
    score = 100 - 15 * rejects  # E-01#7 金丝雀锚点：rules 扣分行
    score -= 10 * sum(bool(_BANNED.search(t)) for t in texts)
    return _clamp(score)


def adapt_score(a, pid) -> float:
    """应变维度：警长归票变更后的跟随率（变更轮他是否跟新归票）；无变更→50。"""
    vs = [v for v in a.votes if v.get("kind") == "放逐" and v.get("call")]
    changed = [cur for prev, cur in zip(vs, vs[1:]) if prev["call"] != cur["call"] and pid in (cur.get("ballots") or {})]
    if not changed:
        return 50.0
    return _clamp(100.0 * sum((c.get("ballots") or {}).get(pid) == c["call"] for c in changed) / len(changed))


def lead_score(a, pid) -> float:
    """带队维度：跟票率（follow_rate）＋公开指认目标数加成（每个 +5，至多 +10）。"""
    base = follow_rate(a, pid)
    targets: set = set()
    for s in _my_speeches(a, pid):
        targets |= set(emotion._attack_targets(str(s.get("text") or "")))
    if targets:
        base = base + 5 * min(len(targets), 2) if base != 50.0 or len(targets) >= 2 else base
    return _clamp(base)


def vote_hit_rate(a, pid):
    """放逐投票命中真狼的比例（好人视角）。"""
    roles = {p["pid"]: p["role"] for p in a.players}
    hits = total = 0
    for v in a.votes:
        if v.get("kind") != "放逐":
            continue
        t = (v.get("ballots") or {}).get(pid)
        if t is None:
            continue
        total += 1
        hits += roles.get(t) in config.WOLF_ROLE_NAMES
    return round(100 * hits / total, 1) if total else 50.0


def seer_check_rate(a, pid):
    """查验产出率（找到狼的比例；非预言家给中性分）。"""
    checks = [e for e in a.night_log if e.get("kind") == "验" and e.get("actor") == pid]
    if not checks:
        return 50.0
    hit = sum(e.get("result") == "狼人" for e in checks)
    return round(100 * hit / len(checks), 1)


def read_accuracy(a, pid):
    """判读准确率：判'疑似表演'的目标当天确有表演的比例（心智理论指标）。"""
    performed = {(s["pid"], s["day"]) for s in a.speeches if s.get("performed")}
    hit = total = 0
    for r in a.reads.get(pid, []):
        if r["verdict"] != "疑似表演":
            continue
        total += 1
        hit += (r["target"], r["day"]) in performed
    return round(100 * hit / total, 1) if total else 50.0


def knife_success_rate(a, pid):
    """狼队刀口成功率：该狼参与的刀实际造成死亡的比例（非狼给中性分）。"""
    if role_of(a, pid) not in config.WOLF_ROLE_NAMES:
        return 50.0
    ok = total = 0
    for e in a.night_log:
        if e.get("kind") == "刀" and pid in e.get("by", []):
            total += 1
            ok += any(d["cause"] in ("夜刀", "双刀") and d["pid"] == e["target"] and d["day"] == e["night"] for d in a.deaths)
    return round(100 * ok / total, 1) if total else 50.0


def follow_rate(a, pid):
    """带队代理指标：与你投同一放逐目标的其他玩家占比。"""
    fr = []
    for v in a.votes:
        if v.get("kind") != "放逐":
            continue
        mine = (v.get("ballots") or {}).get(pid)
        if mine is None:
            continue
        others = [t for q, t in (v.get("ballots") or {}).items() if q != pid]
        if others:
            fr.append(sum(t == mine for t in others) / len(others))
    return round(100 * sum(fr) / len(fr), 1) if fr else 50.0


def hard_scores(a, pid) -> dict:
    """九维硬指标（9/9 真算；缺数据维→50）。"""
    role = role_of(a, pid)
    logic = vote_hit_rate(a, pid) if role not in config.WOLF_ROLE_NAMES \
        else 100 - vote_hit_rate(a, pid)
    return {"info": seer_check_rate(a, pid), "logic": logic, "speech": speech_score(a, pid), "mind": read_accuracy(a, pid), "tactic": knife_success_rate(a, pid), "team": team_score(a, pid), "rules": rules_score(a, pid), "lead": lead_score(a, pid), "adapt": adapt_score(a, pid)}


def hard_total(a, pid) -> float:
    d = hard_scores(a, pid)
    return round(sum(d.values()) / len(d), 1)


def counters(a) -> dict:
    """E-01#3：invalid_targets（night._pick_target 写入 eval_meta）与 vote_violations 计数读取。"""
    em = a.eval_meta or {}
    return {"invalid_targets": dict(em.get("invalid_targets") or {}), "vote_violations": int(em.get("vote_violations") or 0)}


def archive_view(a) -> dict:
    """给评审的上帝视角档案（不含引擎私有标记 performed）。
    1d-02：deaths/votes 含 Death/Vote 实例时 dict 化（A-02 涟漪；dict 记录同为合法拷贝）。"""
    return {
        "winner": a.winner,
        "players": [{"pid": p["pid"], "persona": p["persona"], "role": p["role"]} for p in a.players],
        "deaths": [dict(d) if hasattr(d, "keys") else d for d in a.deaths],  # A-02 涟漪（1d-02）
        "votes": [dict(v) if hasattr(v, "keys") else v for v in a.votes],  # A-02 涟漪（1d-02）
        "speeches": [{"pid": s["pid"], "day": s["day"], "tag": s.get("tag"), "text": str(s.get("text"))[:60]} for s in a.speeches],
        "reads_summary": {str(k): v[-3:] for k, v in a.reads.items()},
    }

