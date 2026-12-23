# -*- coding: utf-8 -*-
"""人设卡质检（自 engine/persona.py 拆出）：schema _schema／修订 _apply_fixes／卡片校验 validate_card／类型检查 _type_ok／关系校验 validate_relationships／科技词扫描 scan_tech，及科技词表 TECH_WORDS/TECH_RE/GUARD、修订表 TEXT_FIXES。人设仓库 CardStore、取卡 load_card/load_all/load_relationships、渲染 render_block 留 persona.py；全部名字经 engine.persona 门面转出。"""
from __future__ import annotations
import json
import pathlib
import re
import yaml


ROOT = pathlib.Path(__file__).resolve().parents[1]


P_DIR = ROOT / "personas"


SCHEMA = P_DIR / "schema.json"


TECH_WORDS = ("AI", "人工智能", "大模型", "语言模型", "算力", "算法", "数据集", "参数量", "程序生成", "机器学习")


TECH_RE = re.compile("|".join(re.escape(w) for w in TECH_WORDS))


GUARD = "\n【铁律】绝不体现任何 AI 或科技属性；社区名与外号不得出现在发言中。"  # 铁律句：渲染末尾固定；校验层豁免（守卫本身不算科技词）


TEXT_FIXES = {  # 任务书 §7.2 三处修正（转换时自动应用）
    "xiaofeiyu": {"算力不够": "脑子转不过来"},
    "xiaou": {"在 AI 娘中常处于管事地位": "在众人中常处于管事地位", "那是为了性能": "那是为了效率"},
}


def _schema() -> dict:
    return json.loads(SCHEMA.read_text(encoding="utf-8"))


def _apply_fixes(slug: str, card: dict) -> dict:
    fixes = TEXT_FIXES.get(slug, {})
    if not fixes:
        return card

    def fix(v):
        if isinstance(v, str):
            for a, b in fixes.items():
                v = v.replace(a, b)
            return v
        if isinstance(v, list):
            return [fix(x) for x in v]
        if isinstance(v, dict):
            return {k: fix(x) for k, x in v.items()}
        return v
    return fix(card)


def validate_card(card: object, schema: dict | None = None) -> list[str]:
    """按 schema.json 校验一张卡：必需字段／类型／枚举／未知字段。输入：卡、可选 schema；输出：错误列表；不抛。"""
    s = schema or _schema()
    errs = []
    if not isinstance(card, dict):
        return ["卡非 dict"]
    for k in s.get("required", []):
        if k not in card:
            errs.append(f"缺必需字段 {k}")
    props = s.get("properties", {})
    for k, v in card.items():
        if k not in props and s.get("additionalProperties") is False:
            errs.append(f"未知字段 {k}")
            continue
        spec = props.get(k, {})
        t = spec.get("type")
        if t and not _type_ok(v, t):
            errs.append(f"{k} 类型应为 {t}")
        if "enum" in spec and v not in spec["enum"]:
            errs.append(f"{k} 不在枚举 {spec['enum']}")
    return errs


def _type_ok(v, t: str) -> bool:
    return {"string": isinstance(v, str), "array": isinstance(v, list), "object": isinstance(v, dict), "number": isinstance(v, (int, float)) and not isinstance(v, bool)}.get(t, True)


def validate_relationships(data: dict, slugs: set) -> list[str]:
    """关系网校验：端点在 slugs∪{human}；数值 [0,1]；AI↔AI 边必须双向声明（不对称即报错）。"""
    errs = []
    edges = {(e.get("from"), e.get("to")) for e in data.get("relations", []) if isinstance(e, dict)}
    for e in data.get("relations", []):
        if not isinstance(e, dict):
            errs.append("关系边非 dict")
            continue
        f, t = e.get("from"), e.get("to")
        for end in (f, t):
            if end not in slugs and end != "human":
                errs.append(f"端点 {end} 不在人设集")
        for k in ("protect", "coop", "rivalry"):
            v = e.get(k, 0)
            if not isinstance(v, (int, float)) or isinstance(v, bool) or not (0 <= v <= 1):
                errs.append(f"{f}->{t} 的 {k} 不在 [0,1]")
        if f in slugs and t in slugs and (t, f) not in edges:
            errs.append(f"关系不对称：{f}->{t} 有、{t}->{f} 无（值可不对称，声明须成对）")
    return errs


def scan_tech(text: str) -> list[str]:
    """科技词扫描（校验层）：返回命中的词表。"""
    return sorted({m.group(0) for m in TECH_RE.finditer((text or "").replace(GUARD, ""))})  # D-06：铁律句豁免
