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

_PUBLIC_TAGS = ("发言", "警上发言", "警长PK", "PK", "遗言", "翻牌发言")
_EVIDENCE_W = re.compile(r"(查杀|金水|报验|验了|票型|发言矛盾|归票|投了)")
_BOTH_SIDES = re.compile(r"(\d+)\s*号(?:是|就是|应该是|肯定是)(狼人|狼|好人|村民)")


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


def _clamp(x) -> float:
    """clamp [0,100]，保留一位小数（E-01 硬要求）。"""
    return float(max(0.0, min(100.0, round(float(x), 1))))


def _segments(text) -> int:
    """按句末标点计段（D-05 骨架同口径）。"""
    return len([p for p in re.split(r"[。！？]", str(text or "")) if p.strip()])


_BANNED = re.compile(r"\d+(?:\.\d+)?\s*[%％]|±\s*\d|概率|胜率")


def _my_speeches(a, pid) -> list:
    return [s for s in a.speeches if s.get("pid") == pid and s.get("tag") == "发言"]


def _public_speeches(a, pid) -> list:
    return [s for s in a.speeches if s.get("pid") == pid and s.get("tag") in _PUBLIC_TAGS]


def _as_dict(v) -> dict:
    d = dict(v) if hasattr(v, "keys") else v
    return d if isinstance(d, dict) else {}


def _my_claims(a, pid) -> list:
    from engine import evidence as E
    return [c for s in _public_speeches(a, pid) for c in E.extract_claims(pid, str(s.get("text") or ""), int(s.get("day") or 0))]


def claim_conflicts(a, pid) -> int:
    """C22-02 矛盾检测（档案层纯函数）。输入：档案、座位；输出：矛盾次数；不抛。
    身份声明出现多种身份 +1；同一目标查验结果前后不一每次 +1；票型承诺与当日实际放逐票不符每次 +1（无实际票不计）。"""
    es = _my_claims(a, pid)
    n = 0
    roles = {c.value for c in es if c.kind == "身份"}
    if len(roles) > 1:
        n += 1
    seen: dict = {}
    for c in es:
        if c.kind != "查验":
            continue
        prev = seen.get(c.target)
        if prev is not None and prev != c.value:
            n += 1
        seen[c.target] = c.value
    actual = {}
    for v in a.votes:
        d = _as_dict(v)
        if d.get("kind") in ("放逐", "放逐PK") and pid in (d.get("ballots") or {}):
            actual[d.get("day")] = int(d["ballots"][pid])
    for c in es:
        if c.kind == "票型" and c.day in actual and c.target is not None and actual[c.day] != c.target:
            n += 1
    return n


def speech_score(a, pid) -> float:
    """发言维度：长度适配 40%＋三段式 40%＋禁数值 20%；无发言→50。
    v22（C22-02）：每次声明矛盾再扣 10（无矛盾＝基线公式同值）。"""
    ss = _my_speeches(a, pid)
    if not ss:
        return 50.0
    texts = [str(s.get("text") or "") for s in ss]
    avg = sum(len(t) for t in texts) / len(texts)
    len_sc = 100.0 if 120 <= avg <= 600 else max(0.0, 100.0 - abs(avg - (120 if avg < 120 else 600)) / 4)
    seg_ok = 100.0 * sum(_segments(t) == 3 for t in texts) / len(texts)
    banned = 100.0 * sum(bool(_BANNED.search(t)) for t in texts) / len(texts)
    return _clamp(0.4 * len_sc + 0.4 * seg_ok + 0.2 * (100.0 - banned) - 10.0 * claim_conflicts(a, pid))


def groundedness_dim(a, pid) -> float:
    """C22-03 可回溯维：引用他人票型/报验（"X号投了Y号""X号报验Y号"）在档案记录里的命中比例；无引用→50（缺数据）。"""
    from engine import evidence as E
    votes = {(vid, int(t)) for v in a.votes if _as_dict(v).get("kind") in ("放逐", "放逐PK") for vid, t in (_as_dict(v).get("ballots") or {}).items()}
    checks = {(c.pid, c.target) for s in a.speeches if s.get("tag") in _PUBLIC_TAGS for c in E.extract_claims(int(s["pid"]), str(s.get("text") or ""), int(s.get("day") or 0)) if c.kind == "查验"}
    total = hit = 0
    for s in _public_speeches(a, pid):
        t = str(s.get("text") or "")
        for m in E._CITED_VOTE.finditer(t):
            total += 1
            hit += (int(m.group(1)), int(m.group(2))) in votes
        for m in E._CITED_CHECK.finditer(t):
            total += 1
            hit += (int(m.group(1)), int(m.group(2))) in checks
    return 50.0 if total == 0 else _clamp(100.0 * hit / total)


def logic_quality_dim(a, pid) -> float:
    """C22-05 逻辑质量（档案层代理）：证据引用占比×(1−"两边都说"占比)；无发言→50。读法表本体在 engine/logic。"""
    ss = _my_speeches(a, pid)
    if not ss:
        return 50.0
    texts = [str(s.get("text") or "") for s in ss]
    ev = sum(1 for t in texts if _EVIDENCE_W.search(t)) / len(texts)
    both = 0
    for t in texts:
        by: dict = {}
        for m in _BOTH_SIDES.finditer(t):
            by.setdefault(m.group(1), set()).add("狼" if m.group(2) in ("狼人", "狼") else "好")
        both += any(len(v) > 1 for v in by.values())
    return _clamp(100.0 * ev * (1.0 - both / len(texts)))


def template_score(a, pid) -> float:
    """Z-20/Z-47 模板化指标：同座位公开发言雷同度，count−1 口径（首次出现不计重复）。
    无发言→50；repeats＝Σ(count−1)；分＝100×(1−repeats/条数)；"两同一异"（3 条 2 同）＝1 次重复→66.7。"""
    ss = [s for s in _public_speeches(a, pid) if str(s.get("text") or "").strip()]
    if not ss:
        return 50.0
    cnt = Counter(str(s.get("text") or "") for s in ss)
    repeats = sum(c - 1 for c in cnt.values())
    return _clamp(100.0 * (1.0 - repeats / len(ss)))


def election_participation(a, pid) -> dict:
    """Z-54（F-01 警选参与度）：{"ran": 是否上警, "votes": 警长/警长PK 投票次数}。输入：档案、座位；输出：dict；不抛。"""
    ran = any(_as_dict(v).get("kind") == "上警" and pid in (_as_dict(v).get("runners") or []) for v in a.votes)
    n = sum(1 for v in a.votes if _as_dict(v).get("kind") in ("警长", "警长PK") and pid in (_as_dict(v).get("ballots") or {}))
    return {"ran": ran, "votes": n}


def extra_dims_of(a) -> dict:
    """E-01 扩展维（不计入九维）：{pid: {template, logic_quality, groundedness, election}}。旧存档缺字段→复盘时重算。"""
    return {p["pid"]: {"template": template_score(a, p["pid"]), "logic_quality": logic_quality_dim(a, p["pid"]), "groundedness": groundedness_dim(a, p["pid"]), "election": election_participation(a, p["pid"])} for p in a.players}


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
