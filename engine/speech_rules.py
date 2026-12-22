# -*- coding: utf-8 -*-
"""D-05 发言风格校验器（v21.0 snap-004 层 2）：三段式骨架／格式禁忌／法官台词／节奏参考——零 LLM、零 comm。
契约：
- load_rules() -> dict（data/speech_rules.yaml）；load_lines() -> dict（data/judge_lines.yaml）。
- check_speech(text, rules=None) -> list[str]：缺段（<3）/超段（>3）＋禁忌命中（数值／元描述／场外／科技）。
  空串 → ["空发言"]。消费方 day._polish_speech：非空即带 rewrite_hint 重写一次，仍非空则裁判警告。
- rewrite_hint(violations, rules) -> str。
- judge_line(key) -> str：法官台词脚本化（缺键返回 ""，不抛）。
- rhythm_role(seat) -> str：节奏角色（仅评估参考）。
v22.0-snap-007（阶段 11）：
- X22-02：judge_script_status() -> {"used": [...代码读取的键], "present": [...表内键], "missing": [...]}——补缺清单（缺键即法官台词静默缺失）。
- C22-09 黑话守卫：load_slang()（data/slang.yaml，容忍 terms 为 list[dict] 或 dict 两种排版）／slang_cap(slug)（熟练度→每百字上限：
  新手 ≤1／熟练 ≤2／老手 ≤3；缺档案按新手）／check_slang(text, slug=None)（超频记违规）。SLANG_GUARD 开关默认 False＝不约束（词典缺→不约束）；
  接线点 day._polish_speech 第13包保留 check_speech 旧路径，开关开后由 rules_registry R6 的校验器可选消费。"""
from __future__ import annotations
import pathlib
import re
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]
RULES_P = ROOT / "data" / "speech_rules.yaml"
LINES_P = ROOT / "data" / "judge_lines.yaml"
SLANG_P = ROOT / "data" / "slang.yaml"
SLANG_GUARD = False  # C22-09 开关：默认关＝不约束
_rules: dict | None = None
_lines: dict | None = None
_slang: dict | None = None
_CAP_BY_LEVEL = {"新手": 1, "熟练": 2, "老手": 3}  # 每百字黑话上限


def load_rules() -> dict:
    global _rules
    if _rules is None:
        _rules = yaml.safe_load(RULES_P.read_text(encoding="utf-8")) if RULES_P.exists() else {}
    return _rules


def load_lines() -> dict:
    global _lines
    if _lines is None:
        _lines = (yaml.safe_load(LINES_P.read_text(encoding="utf-8")) or {}).get("lines", {}) if LINES_P.exists() else {}
    return _lines


def judge_line(key: str) -> str:
    """法官台词（脚本化，每局照念）。输入：键；输出：台词或 ""；不抛。"""
    return str(load_lines().get(key, ""))


_JUDGE_KEYS_USED = ("night_start", "day_start", "runup", "speech", "vote", "pk", "exile", "last_words_rule", "gun", "badge", "duel", "detonate")


def judge_script_status(used_keys=None) -> dict:
    """X22-02 补缺清单：代码读取的键 vs 表内键。输入：可选代码键表；输出：{"used", "present", "missing"}；不抛。"""
    used = list(used_keys) if used_keys is not None else list(_JUDGE_KEYS_USED)
    present = sorted(load_lines())
    return {"used": used, "present": present, "missing": [k for k in used if k not in present]}


def rhythm_role(seat: int) -> str:
    """节奏角色（评估参考，不进提示词）。输入：座位；输出：角色或 ""。"""
    return str((load_rules().get("rhythm") or {}).get("roles", {}).get(seat, ""))


def count_segments(text: str, rules: dict | None = None) -> int:
    """按句末标点计段（非空段）。"""
    ends = ((rules or load_rules()).get("skeleton") or {}).get("sentence_end", "。！？")
    parts = [p for p in re.split(rf"[{re.escape(ends)}]", text or "") if p.strip()]
    return len(parts)


def check_speech(text: str, rules: dict | None = None) -> list[str]:
    """骨架＋禁忌校验。输入：发言、可选规则；输出：违规列表（空＝通过）；不抛。"""
    r = rules or load_rules()
    if not (text or "").strip():
        return ["空发言"]
    out = []
    sk = r.get("skeleton") or {}
    n = count_segments(text, r)
    lo, hi = int(sk.get("min_segments", 3)), int(sk.get("max_segments", 3))
    if n < lo:
        out.append(f"缺段：仅 {n}/{lo} 段（立场/依据/收尾）")
    elif n > hi:
        out.append(f"超过三段：{n} 段——打断")
    for kind, pat in (r.get("forbidden") or {}).items():
        if kind == "numeric":
            if re.search(pat, text):
                out.append("禁数值（百分比/±/小数/概率/胜率）")
        elif isinstance(pat, list):
            for w in pat:
                if w in text:
                    out.append(f"禁{ {'meta': '元描述', 'off_field': '场外', 'tech': '科技词'}.get(kind, kind) }：{w}")
    return out


def rewrite_hint(violations: list, rules: dict | None = None) -> str:
    """重写提示：带违规清单（缺段／命中词）。输入：违规列表；输出：提示串；不抛。"""
    tmpl = (rules or load_rules()).get("rewrite_hint", "请用三段式重写。")
    missing = next((v.split("：")[0] for v in violations if v.startswith("缺段")), "无")
    hits = [v.split("：", 1)[1] for v in violations if "：" in v]
    return tmpl.format(missing=missing, hits=hits or "无")


# ── C22-09 黑话守卫 ──
def load_slang() -> dict:
    """词典：data/slang.yaml；缺文件/坏文件 → {}（词典缺→不约束）。"""
    global _slang
    if _slang is None:
        _slang = yaml.safe_load(SLANG_P.read_text(encoding="utf-8")) if SLANG_P.exists() else {}
    return _slang or {}


def slang_terms() -> list:
    """黑话词表（容忍 terms 为 list[{term,…}] 或 dict{term: meaning}）。"""
    d = load_slang()
    terms = d.get("terms") or {}
    if isinstance(terms, dict):
        return [str(k) for k in terms]
    return [str(t.get("term")) for t in terms if isinstance(t, dict) and t.get("term")]


def slang_cap(slug: str | None) -> int:
    """熟练度→每百字黑话上限：新手 1／熟练 2／老手 3（缺档案按新手）。"""
    lvl = str(((load_slang().get("proficiency") or {}).get(slug or "") or "新手"))
    return int(_CAP_BY_LEVEL.get(lvl, 1))


def check_slang(text: str, slug: str | None = None) -> list[str]:
    """黑话超频校验（SLANG_GUARD 关 → []）。输入：发言、人设 slug；输出：违规列表；不抛。"""
    if not SLANG_GUARD:
        return []
    terms = slang_terms()
    if not terms:
        return []
    t = str(text or "")
    n = sum(1 for term in terms if term in t)
    cap = slang_cap(slug) * max(1, len(t) // 100)
    return [f"黑话超频：{n} 个 > 每百字上限 {slang_cap(slug)}"] if n > cap else []
