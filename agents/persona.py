# -*- coding: utf-8 -*-
"""D-06 人设渲染（agents 层消费 engine/persona）：系统提示人设块、few-shot 开场白、输出层科技词过滤。
契约：
- render(card, rels_data) -> str（常驻＋行为层＋铁律句；≤1200 字，engine.persona.render_block 单源）。
- few_shot(card, already_spoken) -> str | None（仅首日首条发言、仅风格参考；不整句照抄——反模板化由 D-05 校验）。
- filter_output(text) -> (text, hits)：命中科技词即标记重写（输出层守卫；提示词层＝铁律句，校验层＝engine.persona.scan_tech）。
- system_persona_block(g, p) -> str：按座位取卡（经 config.seating slug）；无卡（人类/未落盘）返回 ""（基线 build_system_core 的 per 字段路径仍有效）。
v22.0-snap-007（阶段 9）：
- X22-03 开场白库：dedupe_openers(examples) 去重纯函数（完全相同或相似度 ≥0.9 的后到条目删除）；load_openers() 读 data/speech_examples.yaml（第20包在场，缺文件→{}）；
  few_shot 优先取库条目（按 slug），其次卡 opening_example；_OPENERS 进程内缓存＋reset_openers。
- N22-10 人格演化引擎：evolution_log（delta 纯函数：复盘最弱维→可变参数微调，单局漂移 ≤ EVOLUTION_CAP）／apply_deltas（只改 MUTABLE_FIELDS，
  IDENTITY_FIELDS 身份锚强制回填）／record_evolution（EVOLUTION_ENABLED 默认 False＝现行，不写盘；True 追加 data/evolution.json）。
- D22-09 身份锚：IDENTITY_FIELDS 永不参与演化（只改风格参数不改人格）。"""
from __future__ import annotations
import json
import pathlib
import config
from engine import persona as P
ROOT = pathlib.Path(__file__).resolve().parents[1]
EVOLUTION_ENABLED = False  # N22-10 开关：默认关＝现行（不写盘、不改卡）
EVOLUTION_CAP = 0.05  # 单局单参数漂移上限
EVOLUTION_PATH = ROOT / "data" / "evolution.json"
IDENTITY_FIELDS = ("core_identity", "personality_core", "soul_traits", "appearance")  # D22-09 身份锚：演化永不触碰
MUTABLE_FIELDS = ("aggression", "opening_example")  # 可演化参数（受 EVOLUTION_CAP；wolf_style 不自动改）
OPENERS_PATH = ROOT / "data" / "speech_examples.yaml"
_OPENERS: dict | None = None


def system_persona_block(g, p) -> str:
    """取本座位人设卡并渲染（含关系行）。人类座位或卡未落盘 → ""。不抛。"""
    if p.human:
        return ""
    slug = _slug_of(g, p)
    card = P.load_card(slug) if slug else {}
    if not card:
        return ""
    return P.render_block(card, P.relation_lines(P.store().relationships(), slug))


def _slug_of(g, p) -> str | None:
    per = g.personas.get(p.id) or {}
    return per.get("slug") or per.get("seat_slug")


def dedupe_openers(examples: dict, near: float = 0.9) -> dict:
    """X22-03 去重纯函数：空串丢弃；与已保留条目完全相同或 difflib 相似度 ≥ near 的后到条目删除（保留首见键）。输入：{slug: 开场白}；输出：去重后 dict；不抛。"""
    from difflib import SequenceMatcher
    out: dict = {}
    for k, v in (examples or {}).items():
        t = str(v or "").strip()
        if not t:
            continue
        if any(t == str(x) or SequenceMatcher(None, t, str(x)).ratio() >= near for x in out.values()):
            continue
        out[k] = t
    return out


def load_openers() -> dict:
    """开场白库（进程内缓存；缺文件→{}）。"""
    global _OPENERS
    if _OPENERS is None:
        if OPENERS_PATH.exists():
            import yaml
            try:
                raw = (yaml.safe_load(OPENERS_PATH.read_text(encoding="utf-8")) or {}).get("examples", {})
            except Exception:  # noqa: BLE001 —— 坏库不致命
                raw = {}
            _OPENERS = dedupe_openers(raw)
        else:
            _OPENERS = {}
    return dict(_OPENERS)


def reset_openers() -> None:
    """清空开场白库缓存（库文件变更后调用）。"""
    global _OPENERS
    _OPENERS = None


def few_shot(card: dict, already_spoken: bool) -> str | None:
    """首日首条发言的开场白参考（仅学语气）。输入：卡、是否已发言；输出：参考串或 None。
    v22（X22-03）：优先开场白库（按 slug，已去重），其次卡 opening_example。"""
    if already_spoken:
        return None
    ex = load_openers().get(card.get("slug")) or card.get("opening_example")
    if not ex:
        return None
    return f"首日开场语气参考（只学语气和节奏，禁止照抄原句，内容必须出自本局实际）：「{ex}」"


def filter_output(text: str) -> tuple[str, list[str]]:
    """输出层守卫：扫描发言中的科技词（命中即交 D-05 重写）；不改写文本本身。输入：原文；输出：(原文, 命中列表)。"""
    return text, P.scan_tech(text)


# ── N22-10 人格演化引擎（开关默认关；双轨：关＝现行）──
def evolution_log(g, p, result: dict | None) -> list:
    """delta 纯函数：复盘最弱维 → 对应可变参数微调（|Δ| ≤ EVOLUTION_CAP）。输入：g/座位/复盘结果；输出：delta 列表（只读，不写盘）；不抛。
    口径：发言/规则/读心短板 → aggression 略降（少冒进）；带队/应变/刀口短板 → aggression 略升（更主动）；无数据→[]。"""
    if not result or not result.get("ok"):
        return []
    dims = ((result.get("peer_dims") or result.get("hard_dims") or {}).get(p.id)) or {}
    if not dims:
        return []
    worst = min(dims, key=dims.get)
    delta = {"pid": p.id, "name": (g.personas.get(p.id) or {}).get("name"), "day": g["day"], "worst": worst, "score": dims[worst]}
    if worst in ("speech", "rules", "mind"):
        delta["aggression"] = -EVOLUTION_CAP
    elif worst in ("lead", "adapt", "tactic"):
        delta["aggression"] = EVOLUTION_CAP
    else:
        return []
    return [delta]


def apply_deltas(card: dict, deltas: list) -> dict:
    """按 delta 改卡副本：只改 MUTABLE_FIELDS（aggression clamp [0,1]，单次 |Δ| ≤ EVOLUTION_CAP）；IDENTITY_FIELDS 强制回填原值。"""
    out = dict(card)
    for d in deltas or []:
        step = max(-EVOLUTION_CAP, min(EVOLUTION_CAP, float(d.get("aggression", 0))))
        if step and isinstance(out.get("aggression"), (int, float)) and not isinstance(out.get("aggression"), bool):
            out["aggression"] = round(min(1.0, max(0.0, out["aggression"] + step)), 3)
    for f in IDENTITY_FIELDS:
        out[f] = card.get(f)  # 身份锚：永不改人格
    return out


def record_evolution(g, result: dict | None = None) -> dict:
    """双轨写点：EVOLUTION_ENABLED=False → {} 不落盘；True → 每座位每局一条追加 data/evolution.json（滚动 500 条）。不抛。"""
    if not EVOLUTION_ENABLED:
        return {}
    entries = []
    for p in g.players:
        if p.human:
            continue
        entries += evolution_log(g, p, result)
    if not entries:
        return {}
    try:
        data = json.loads(EVOLUTION_PATH.read_text(encoding="utf-8")) if EVOLUTION_PATH.exists() else {"log": []}
    except Exception:  # noqa: BLE001 —— 坏日志不致命：从空开始
        data = {"log": []}
    data["log"] = (data.get("log", []) + entries)[-500:]
    EVOLUTION_PATH.parent.mkdir(parents=True, exist_ok=True)
    EVOLUTION_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"recorded": len(entries)}
