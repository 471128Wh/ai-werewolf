# -*- coding: utf-8 -*-
"""E-03 学习闭环（v21.0 snap-004 层 5）：复盘结果 → 下一局行为。
五子项：
- 闭环打通：复盘 hard_dims／peer_dims 与 AI 失误库 → 跨局提示（cross_game_note）→ meta.familiar_block → private_info → 发言/投票/刀口/竞选所有决策相位（D 组行为改变的唯一接线点；计票规则不改）
- 局内学习：本座本局格式违规与目标解析失败 → 即时提醒（in_game_note）
- 对手建模：本局判读聚合（opponent_model）＋投票权重值（vote_weights，提示层输入，不进计票）
- 战术提炼：tactics 成功率最高打法（tactic_hints）
- 学习速度控制：games < 2 不学；提示按 NOTE_EVERY 局重算并缓存（防逐局抖动）
失误库来源：absorb_game_errors 从 g["eval_meta"]["events"]（schema_reject）按人设名入 database.errors。
契约：全部纯函数式读（database.load 传入或内部读取）、零 LLM、不抛；写库由调用方 save。
v22.0-snap-007（阶段 10，D22-02／D22-05／R22-02）：
- similar_hint(g, store=None, db=None) -> str：相似局面检索（database.few_shot_from_db＋lessons.similar_cases RAG-lite）→ few-shot 提示（≤300 token）
- cross_game_note_ex(db, name, g=None, store=None) -> str：旧提示＋相似局面＋Top-3 学习提醒（默认不接线＝旧路径 familiar_block 仍调 cross_game_note）
- reflect(g, result=None, store=None, db=None) -> dict：日终反思钩子——软信号→LessonStore、复盘最弱维→Lesson、失误库吸收、知识仓概览（review/web 局终可调）
- dims 单源：cross_game_note 仍读 database dims（旧路径）；UNIFY 开关见 database.UNIFY_DIMS／unified_dims"""
from __future__ import annotations
from engine import database
NOTE_EVERY = 3  # 学习速度控制：每 3 局重算一次跨局提示
MIN_GAMES_TO_LEARN = 2
HINT_BUDGET = 300  # D22-08 Top-3 注入渲染 ≤300 token
_note_cache: dict = {}
def _name_of(g, pid) -> str | None:
    return (g.personas.get(pid) or {}).get("name")
def tactic_hints(prof: dict) -> list:
    """战术提炼：tactics 中成功率最高且样本 ≥2 的打法。输入：画像；输出：提示列表；不抛。"""
    rated = [(t, v["ok"] / v["n"]) for t, v in (prof.get("tactics") or {}).items() if v.get("n", 0) >= 2]
    if not rated:
        return []
    rated.sort(key=lambda x: -x[1])
    return [f"你的打法数据里「{rated[0][0]}」撑过前三天的比例最高（{round(100 * rated[0][1])}%）——可沿用"]
def cross_game_note(db: dict, name: str) -> str:
    """跨局复盘提示（最弱维／最强维／战术提炼／失误库）。输入：库、人设名；输出：提示串（无档案或 <2 局→""）；不抛。
    速度控制：缓存键＝(人设名, games − games % NOTE_EVERY)——同一 3 局窗口内复用同一提示。"""
    prof = database.profile(db, name)
    games = prof.get("games", 0)
    if games < MIN_GAMES_TO_LEARN:
        return ""
    slot = games - games % NOTE_EVERY
    cached = _note_cache.get((name, slot))
    if cached:
        return cached
    parts = []
    dims = prof.get("dims") or {}
    if dims:
        worst = min(dims, key=dims.get)
        best = max(dims, key=dims.get)
        parts.append(f"你最弱的一项是{worst}（{dims[worst]:.0f}分），下局注意；最强是{best}（{dims[best]:.0f}），保持")
    parts += tactic_hints(prof)
    errs = database.errors_of(db, name)
    if errs:
        last = errs[-1]
        parts.append(f"失误记录：上次“{last['kind']}：{last['detail'][:30]}”，别再犯")
    note = "；".join(parts)
    _note_cache[(name, slot)] = note
    return note
def in_game_note(g, p) -> str:
    """局内学习：本座本局格式未达标事件数与目标解析失败数。输入：g/玩家；输出：提醒串（无违规→""）；不抛。"""
    em = g.get("eval_meta") or {}
    n = sum(1 for e in em.get("events", []) if e.get("kind") == "schema_reject" and e.get("actor") == p.id)
    it = int((em.get("invalid_targets") or {}).get(p.id, 0))
    parts = []
    if n:
        parts.append(f"本局你有{n}次输出格式未达标（重问消耗了行动机会）")
    if it:
        parts.append(f"目标解析失败{it}次（只回座位号）")
    return "；".join(parts)
def opponent_model(g, p) -> str:
    """对手建模（局内）：按目标聚合本座判读类型。输入：g/玩家；输出：提示串（无判读→""）；不抛。"""
    reads = g["opponent_reads"].get(p.id, [])
    if not reads:
        return ""
    by_tgt: dict = {}
    for r in reads:
        by_tgt.setdefault(r["target"], []).append(r["verdict"])
    parts = []
    for tid, vs in sorted(by_tgt.items(), key=lambda kv: -len(kv[1]))[:3]:
        top = max(set(vs), key=vs.count)
        parts.append(f"{tid}号偏{top}×{vs.count(top)}")
    return "；".join(parts)
def _seat_by_slug(g, slug) -> int | None:
    if slug == "human":
        return next((q.id for q in g.players if q.human), None)
    return next((q.id for q in g.players if (g.personas.get(q.id) or {}).get("slug") == slug), None)
def vote_weights(g, p, db: dict | None = None, rels: dict | None = None) -> dict:
    """对手建模→投票权重值（提示层输入，不进计票）。基线 0.5；判读'倒钩嫌疑/冲锋流'每次 +0.15；
    对手画像 logic ≥70 → +0.1；关系 rivalry >0.5 → +0.1；clamp [0,1]。输入：g/玩家/可选库与关系网；输出：{pid: 权重}；不抛。"""
    base = {q.id: 0.5 for q in g.players if q.alive and q.id != p.id}
    for r in g["opponent_reads"].get(p.id, []):
        if r["verdict"] in ("倒钩嫌疑", "冲锋流") and r["target"] in base:
            base[r["target"]] += 0.15
    if db:
        for q in g.players:
            if q.id not in base:
                continue
            name = _name_of(g, q.id)
            prof = database.profile(db, name) if name else {}
            if (prof.get("dims") or {}).get("logic", 50) >= 70:
                base[q.id] += 0.1
    if rels is not None:
        me = (g.personas.get(p.id) or {}).get("slug")
        for e in rels.get("relations", []):
            if e.get("from") == me and e.get("rivalry", 0) > 0.5:
                t = _seat_by_slug(g, e.get("to"))
                if t in base:
                    base[t] += 0.1
    return {k: round(min(1.0, max(0.0, v)), 2) for k, v in base.items()}
def absorb_game_errors(db: dict, g) -> dict:
    """失误库吸收：eval_meta.events 的 schema_reject 按人设名、按相位去重写入 database.errors。返回库（调用方 save）。"""
    seen = set()
    for e in (g.get("eval_meta") or {}).get("events", []):
        if e.get("kind") != "schema_reject":
            continue
        name = _name_of(g, e.get("actor"))
        key = (name, e.get("phase"))
        if not name or key in seen:
            continue
        seen.add(key)
        database.add_error(db, name, "格式未达标", f"{e.get('phase')}相位：{str(e.get('raw') or '')[:40]}")
    return db
# ── v22.0-snap-007（阶段 10）──
def similar_hint(g, store=None, db: dict | None = None, top_k: int = 3) -> str:
    """D22-02 相似局面检索消费：database.few_shot_from_db（Top-3 局面）＋lessons.similar_cases（RAG-lite 条件向量）→ few-shot 提示。
    输入：g/可选知识仓/可选库；输出：提示串（≤HINT_BUDGET 字符）或 ""；任何异常退化为 ""（不阻塞决策）。"""
    try:
        parts = []
        db = db if db is not None else database.load()
        sheriff_name = (g.personas.get(g.get("sheriff")) or {}).get("name") if g.get("sheriff") else None
        fw = database.few_shot_from_db(db, g.board_id, g["day"], g.get("wolf_strategy"), sheriff_name, top_k)
        if fw:
            parts.append(fw)
        if store is not None:
            from engine import lessons
            fs = lessons.few_shot_from_cases(lessons.similar_cases(store, g.board_id, g["day"], top_k), top_k)
            if fs:
                parts.append(fs)
        return "\n".join(parts)[:HINT_BUDGET]
    except Exception:  # noqa: BLE001 —— 检索是先验，不是决策依据
        return ""
def cross_game_note_ex(db: dict, name: str, g=None, store=None) -> str:
    """跨局提示扩展版：旧 cross_game_note（逐字保留）＋相似局面＋Top-3 学习提醒（≤300 token）。默认不接线（familiar_block 仍调旧函数）。"""
    note = cross_game_note(db, name)
    parts = [note] if note else []
    if g is not None:
        sh = similar_hint(g, store, db)
        if sh:
            parts.append(sh)
    if store is not None:
        from engine import lessons
        lr = lessons.render(lessons.LessonStore.top(store, name) if isinstance(store, lessons.LessonStore) else [])
        if lr:
            parts.append(lr)
    return "\n".join(parts)
def reflect(g, result: dict | None = None, store=None, db: dict | None = None) -> dict:
    """D22-05 日终反思钩子（review/web/eval 局终可调）：
    ①软信号（schema_reject/guess/leak）→LessonStore；②复盘最弱维→Lesson；③失误库吸收（旧路径同口径）；④知识仓概览入画像库。
    输入：g/可选复盘结果/可选知识仓/可选库；输出：计数 dict；不抛。store None → 用默认仓并落盘；db 由调用方 save（旧口径）。"""
    out = {"lessons_added": 0, "reflected": 0, "errors": 0}
    try:
        from engine import lessons
        db = db if db is not None else database.load()
        st = store if store is not None else lessons.LessonStore().load()
        out["lessons_added"] = lessons.absorb_soft_signals(st, g)
        out["reflected"] = len(lessons.reflect_on_game(st, g, result))
        before = len(db.get("errors", []))
        absorb_game_errors(db, g)
        out["errors"] = len(db.get("errors", [])) - before
        if store is None:
            st.save()
        database.record_lessons_stats(db, st)
    except Exception:  # noqa: BLE001 —— 反思是观测与学习，不阻塞收尾
        return out
    return out
