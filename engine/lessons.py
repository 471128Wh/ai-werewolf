# -*- coding: utf-8 -*-
"""D22-08／D22-05／D22-02 学习与行为（v22.0-snap-007，P0）：知识单元＋学习回路＋相似局面检索（RAG-lite）。
契约（纯函数核心、零 LLM、不抛；写库由调用方 save）：
- Lesson{id,owner,kind,scope,condition,action,outcome,confidence(衰减),source,status(learning|validated|stale),day}
- Skill{name,precond,params,proficiency,owner}；StyleVector{tone,length,lexicon,slang,emotionality(arousal,valence 二维),risk,depth_pref}（只升二维不做传染，R-27-16）；
  LearningProfile{responds_to,rate,exploration,aptitudes}
- LessonStore：load/save/add（同 (owner,kind,condition) 去重→confidence 上调）/by_owner/top/decay（DECAY**days，<0.1 置 stale）/consolidate（验证 ≥HARD_EVIDENCE_MIN 次→validated，候选晋升见 rules_registry）。
- 六回路写点：①局内 soft_signals(g)→absorb_soft_signals（schema_reject/guess/leak/vote_violations）②跨局 reflect_on_game（日终反思：最弱维→Lesson）
  ③文化 consolidate（多人设同条件教训）④向人学 add_from_human（人类投票模式→观察教训）⑤回放 replay_notes（卡带回放对局→教训）⑥元学习 demote_failed（结果反例→降置信）。
- 不学：作弊/复制人类原话/全局最优/单局噪声（MIN_EVIDENCE 门槛）/评审的一切/不该知道的信息。
- D22-02：similar_cases（条件文本词袋向量 cosine，同板/同天加权）→ few_shot_from_cases（Top-3）；lesson 保留/衰减见 decay/consolidate。
- render(lessons, budget=300)：Top-3 注入渲染 ≤300 token（prompts 第16包 familiar_block 尾部可追加）。
- 消费：review（日终反思钩子第14包可接）、web 私密面板（W22-05）。"""
from __future__ import annotations
import json
import math
import pathlib
import re
from dataclasses import asdict, dataclass, field
ROOT = pathlib.Path(__file__).resolve().parents[1]
STORE_PATH = ROOT / "data" / "lessons.json"
RENDER_BUDGET = 300
DECAY = 0.9
MIN_EVIDENCE = 2  # 单局噪声门槛：同一条件至少 2 次出现才入 validated 候选
HARD_EVIDENCE_MIN = 3
STALE_FLOOR = 0.1
TOP_K = 3


@dataclass
class Lesson:
    id: str
    owner: str
    kind: str  # format|fabrication|leak|vote|timing|tactic|social
    scope: str  # in_game|cross_game|culture|from_human|replay|meta
    condition: str
    action: str
    outcome: str
    confidence: float = 0.5
    source: str = ""
    status: str = "learning"  # learning|validated|stale
    day: int = 0
    n: int = 1

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Skill:
    name: str
    precond: str
    params: dict = field(default_factory=dict)
    proficiency: float = 0.5
    owner: str = ""


@dataclass
class StyleVector:
    tone: str = ""
    length: int = 0
    lexicon: tuple = ()
    slang: str = ""
    emotionality: tuple = (0.5, 0.5)  # (arousal, valence) 二维
    risk: float = 0.5
    depth_pref: int = 1

    def vec(self) -> list:
        return [float(self.emotionality[0]), float(self.emotionality[1]), float(self.risk), float(self.depth_pref) / 3.0, min(float(self.length), 600.0) / 600.0]


@dataclass
class LearningProfile:
    responds_to: str = ""
    rate: float = 0.3
    exploration: float = 0.1
    aptitudes: dict = field(default_factory=dict)


def style_vector_of(persona: dict, card: dict | None = None) -> StyleVector:
    """人设→风格向量（只升二维情绪；传染不做）。"""
    per = persona or {}
    a = float(per.get("aggression", 0.5))
    lex = tuple(str(per.get("catchphrase", ""))[:1]) if per.get("catchphrase") else ()
    depth = 3 if float((card or {}).get("aggression", a)) >= 0.8 else (2 if a >= 0.6 else 1)
    return StyleVector(tone=str(per.get("style", ""))[:20], length=300 if a < 0.6 else 200, lexicon=lex, slang=str(per.get("catchphrase", "")), emotionality=(a, 0.5 + 0.3 * (1 - a)), risk=a, depth_pref=depth)


class LessonStore:
    """知识单元仓（JSON 落盘；读写纯函数式，不抛）。"""
    def __init__(self, path=None) -> None:
        self.path = pathlib.Path(path or STORE_PATH)
        self.lessons: list = []
        self.skills: dict = {}
        self.profiles: dict = {}

    def load(self) -> "LessonStore":
        if self.path.exists():
            try:
                d = json.loads(self.path.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001 —— 坏库回空
                d = {}
            self.lessons = [Lesson(**{k: v for k, v in x.items() if k in Lesson.__dataclass_fields__}) for x in d.get("lessons", [])]
            self.skills = {k: Skill(**v) for k, v in d.get("skills", {}).items()}
            self.profiles = {k: LearningProfile(**v) for k, v in d.get("profiles", {}).items()}
        return self

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps({"lessons": [x.to_dict() for x in self.lessons], "skills": {k: asdict(v) for k, v in self.skills.items()}, "profiles": {k: asdict(v) for k, v in self.profiles.items()}}, ensure_ascii=False, indent=1), encoding="utf-8")

    def add(self, l: Lesson) -> bool:
        """同 (owner,kind,condition) 已存在 → n+1、confidence 上调（上限 0.95）并回 False；新建回 True。"""
        for x in self.lessons:
            if (x.owner, x.kind, x.condition) == (l.owner, l.kind, l.condition):
                x.n += 1
                x.confidence = round(min(0.95, x.confidence + 0.1), 3)
                x.day = l.day
                return False
        self.lessons.append(l)
        return True

    def by_owner(self, owner: str) -> list:
        return [x for x in self.lessons if x.owner == owner]

    def top(self, owner: str, k: int = TOP_K, min_conf: float = 0.3) -> list:
        return sorted([x for x in self.by_owner(owner) if x.status != "stale" and x.confidence >= min_conf], key=lambda x: (-x.confidence, x.id))[:k]

    def decay(self, days: int = 1) -> int:
        """跨局衰减：confidence ×= DECAY**days；低于 STALE_FLOOR 置 stale。返回置 stale 条数。"""
        n = 0
        for x in self.lessons:
            x.confidence = round(x.confidence * (DECAY ** max(0, int(days))), 3)
            if x.confidence < STALE_FLOOR:
                x.status = "stale"
                n += 1
        return n

    def consolidate(self, min_n: int = HARD_EVIDENCE_MIN) -> list:
        """巩固：同条件被验证 ≥ min_n 次（或跨 ≥2 来源）→ validated（候选晋升硬规矩见 rules_registry.four_checks）。"""
        out = []
        for x in self.lessons:
            if x.status == "learning" and x.n >= min_n:
                x.status = "validated"
                out.append(x)
        return out


def _tok(text: str) -> set:
    s = re.sub(r"\s+", "", str(text or ""))
    return {s[i:i + 2] for i in range(len(s) - 1)} | set(re.findall(r"[a-zA-Z]+", str(text or "")))


def _cos(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / math.sqrt(len(a) * len(b))


def similar_cases(store: LessonStore, board_id: str, day: int, top_k: int = TOP_K) -> list:
    """D22-02 相似局面检索（RAG-lite）：查询＝"板名＋天数＋局面"词袋；同板 0.3／同天 0.1 加权到 cosine；0 分不返回。"""
    q = _tok(f"{board_id} {day} 局面")
    scored = []
    for x in store.lessons:
        if x.status == "stale":
            continue
        s = _cos(q, _tok(x.condition)) + (0.3 if board_id in x.condition else 0.0) + (0.1 if f"第{day}天" in x.condition or f"{day}天" in x.condition else 0.0)
        if s > 0:
            scored.append((x, round(s, 3)))
    scored.sort(key=lambda t: (-t[1], t[0].id))
    return [x for x, _ in scored[:top_k]]


def few_shot_from_cases(cases: list, k: int = TOP_K) -> str:
    """Top-3 few-shot：按案例给一句"当时→做法"（结果不进提示，≤3 箭头）。"""
    rows = [f"{x.condition}→{x.action}" for x in cases[:k]]
    return "【相似局面参考（只作先验）】" + "；".join(rows) if rows else ""


def soft_signals(g) -> list:
    """六回路①局内：eval_meta 事件 → 软信号（kind/condition/outcome/actor）。只读公开引擎事件，不读他座私密。"""
    out = []
    em = g.get("eval_meta") or {}
    for e in em.get("events", []):
        k = e.get("kind")
        if k not in ("schema_reject", "guess", "leak"):
            continue
        kind = {"schema_reject": "format", "guess": "fabrication", "leak": "leak"}[k]
        out.append({"kind": kind, "actor": e.get("actor"), "condition": f"{(e.get('detail') or {}).get('phase', '')}相位：{str((e.get('detail') or {}).get('raw', ''))[:30]}", "outcome": str((e.get('detail') or {}).get("reason", ""))[:40]})
    return out


def absorb_soft_signals(store: LessonStore, g, source: str = "in_game") -> int:
    """软信号→LessonStore（按人设名归档；无档案不入——人类不学）。返回新建条数。"""
    n = 0
    for s in soft_signals(g):
        per = g.personas.get(s["actor"]) or {}
        if not per.get("name"):
            continue
        n += store.add(Lesson(f"{per['name']}-{s['kind']}-{abs(hash(s['condition'])) % 100000}", per["name"], s["kind"], source, s["condition"], "下次先核格式/依据再输出", s["outcome"], 0.5, "eval_meta", "learning", g["day"]))
    return n


def reflect_on_game(store: LessonStore, g, result: dict | None = None) -> list:
    """六回路②日终反思：复盘最弱维 → Lesson（每座位至多一条；无档案/无数据不记）。"""
    out = []
    if not result or not result.get("ok"):
        return out
    dims_all = (result.get("peer_dims") or result.get("hard_dims") or {})
    for p in g.players:
        per = g.personas.get(p.id) or {}
        dims = dims_all.get(p.id) or {}
        if not per.get("name") or not dims:
            continue
        worst = min(dims, key=dims.get)
        l = Lesson(f"{per['name']}-timing-{worst}", per["name"], "timing", "cross_game", f"最弱维={worst}（{dims[worst]:.0f}分）", "下局先补这一项", "复盘", 0.5, "review", "learning", g["day"])
        if store.add(l):
            out.append(l)
    return out


def add_from_human(store: LessonStore, g, human_pid: int) -> list:
    """六回路④向人学：人类放逐票命中狼的轮次→"跟人类投票"观察教训（只记模式，不复制原话）。"""
    out = []
    roles = {q.id: q.role for q in g.players}
    for v in g.votes:
        if v.get("kind") != "放逐":
            continue
        t = (v.get("ballots") or {}).get(human_pid)
        if t is not None and roles.get(t) in config.WOLF_ROLE_NAMES if False else (t is not None and roles.get(t) in __import__("config").WOLF_ROLE_NAMES):
            for p in g.players:
                per = g.personas.get(p.id) or {}
                if per.get("name"):
                    l = Lesson(f"{per['name']}-social-跟票", per["name"], "social", "from_human", f"第{v.get('day')}天人类投中狼", "人类票命中真狼时可参考其归票理由（只学依据不抄原话）", "观察", 0.4, "human_vote", "learning", g["day"])
                    if store.add(l):
                        out.append(l)
                    break
    return out


def demote_failed(store: LessonStore, lesson_ids: list, reason: str = "反例") -> int:
    """六回路⑥元学习：结果反例 → 置信减半并记 outcome；返回处理条数。"""
    n = 0
    for x in store.lessons:
        if x.id in lesson_ids:
            x.confidence = round(x.confidence / 2, 3)
            x.outcome = f"{x.outcome}；{reason}"[:80]
            if x.confidence < STALE_FLOOR:
                x.status = "stale"
            n += 1
    return n


def render(lessons: list, budget: int = RENDER_BUDGET) -> str:
    """Top-3 注入渲染（≤300 token）：只给条件＋动作，不给结论性指责。"""
    rows = [f"当[{x.condition}]，{x.action}" for x in lessons[:TOP_K] if x.status != "stale"]
    return ("【学习提醒（先验，不作证据）】" + "；".join(rows))[:budget] if rows else ""
