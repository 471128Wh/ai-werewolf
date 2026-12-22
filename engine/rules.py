# -*- coding: utf-8 -*-
"""RulesSpec 读取器（R22-01 规则即数据；Q-40 strict）。契约：
- spec() -> dict|None：data/boards/spec.yaml＋data/boards/<板>.yaml 合并；不合法抛 config.ConfigError；缺文件 → None（调用方回退 config）。
- boards()/board(bid)/board_ids()；roles()/wolf_role_names()/small_wolves()/wolf_team()/god_roles()/detonate_roles()
- gun_ok_causes()/gun_ok_extra()/death_causes()/night_attribution()/forced_actions()/action_handler(name)/interaction(key)/sheriff_weight()
- config_from_spec() -> 与 config 同形常量字典（双轨对照用）；board_cases() -> [(bid, board)]（test_boards 由 spec 生成用例）
- validate_spec(s) -> list[str]；validate_rules_cards(data) -> list[str]；rules_cards() -> list
- slang()/slang_terms()/slang_budget(proficiency) -> int（C22-09：黑话条数按熟练度限额）
零行为变化：各取值函数在 spec 缺失时回退 config 内联常量；消费方接线在 night/settle/day/tests 各包。"""
from __future__ import annotations
import functools
import pathlib
import config
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]
SPEC_P = ROOT / "data" / "boards" / "spec.yaml"
BOARDS_D = ROOT / "data" / "boards"
CARDS_P = ROOT / "data" / "rules_cards.yaml"
SLANG_P = ROOT / "data" / "slang.yaml"


def _yaml(p: pathlib.Path):
    try:
        return yaml.safe_load(p.read_text(encoding="utf-8")) if p.exists() else None
    except yaml.YAMLError:
        return None


def validate_spec(s: dict) -> list[str]:
    """RulesSpec 校验。输入：spec dict；输出：错误串列表（空＝合法）；不抛。"""
    errs: list = []
    seats = int(s.get("seats", 12))
    roles, acts = s.get("roles") or {}, s.get("night_actions") or {}
    causes = s.get("death_causes") or []
    for r, v in roles.items():
        if not isinstance(v, dict) or v.get("camp") not in ("好人", "狼"):
            errs.append(f"角色 {r} 阵营非法")
    for bid, b in (s.get("boards") or {}).items():
        gods, wolves = b.get("gods") or [], b.get("wolves") or []
        if not gods:
            errs.append(f"板 {bid} 无神职——开局即屠边")
        if len(gods) + len(wolves) > seats:
            errs.append(f"板 {bid} 席位不守恒 {len(gods) + len(wolves)}>{seats}")
        if not (1 <= len(wolves) <= 6):
            errs.append(f"板 {bid} 狼数 {len(wolves)} 越界")
        if "wolf_knife" not in (b.get("night_order") or []):
            errs.append(f"板 {bid} 夜序缺 wolf_knife")
        for r in list(gods) + list(wolves):
            if r not in roles:
                errs.append(f"板 {bid} 角色 {r} 未登记")
        for a in b.get("night_order") or []:
            if a not in acts:
                errs.append(f"板 {bid} 夜序动作 {a} 未登记")
    for k in ("gun_ok_causes", "night_attribution"):
        for c in s.get(k) or []:
            if c not in causes:
                errs.append(f"{k} 死因 {c} 未登记")
    return errs


@functools.lru_cache(maxsize=1)
def spec() -> dict | None:
    """RulesSpec（spec＋各板文件合并）；缺/坏文件 → None；不合法 → ConfigError（Q-40 strict）。"""
    s = _yaml(SPEC_P)
    if not isinstance(s, dict):
        return None
    boards: dict = {}
    if BOARDS_D.exists():
        for p in sorted(BOARDS_D.glob("*.yaml")):
            b = _yaml(p)
            if p.name != "spec.yaml" and isinstance(b, dict) and b.get("id") == p.stem:
                boards[p.stem] = b
    s["boards"] = boards or s.get("boards") or {}
    errs = validate_spec(s)
    if errs:
        raise config.ConfigError("RulesSpec 不合法：" + "；".join(errs))
    return s


def boards() -> dict:
    """板子表（spec 在场→由 spec 生成；否则 config.BOARDS 拷贝）。"""
    s = spec()
    if s:
        return {bid: {"name": b["name"], "gods": list(b["gods"]), "wolves": list(b["wolves"]), "night_order": list(b["night_order"])} for bid, b in s["boards"].items()}
    return {bid: dict(b) for bid, b in config.BOARDS.items()}


def board_ids() -> list:
    return list(boards())


def board(bid: str) -> dict:
    return boards()[bid]


def board_cases() -> list:
    """由 spec 生成用例原料：[(bid, board)]。"""
    return list(boards().items())


def roles() -> dict:
    s = spec()
    return dict(s.get("roles") or {}) if s else {}


def _by(pred) -> set:
    s = spec()
    if not s or not s.get("roles"):
        return None
    return {r for r, v in s["roles"].items() if pred(v)}


def wolf_role_names() -> set:
    x = _by(lambda v: v.get("camp") == "狼")
    return set(x) if x is not None else set(config.WOLF_ROLE_NAMES)


def small_wolves() -> set:
    x = _by(lambda v: v.get("camp") == "狼" and v.get("small"))
    return set(x) if x is not None else set(config.SMALL_WOLF_ROLES)


def wolf_team() -> tuple:
    return tuple(wolf_role_names() - small_wolves())


def god_roles() -> set:
    x = _by(lambda v: v.get("camp") == "好人" and v.get("team") == "神")
    return set(x) if x is not None else set(config.GOD_ROLE_NAMES)


def detonate_roles() -> tuple:
    x = _by(lambda v: v.get("detonate"))
    return tuple(sorted(x)) if x is not None else config.DETONATE_ROLES


def gun_ok_causes() -> tuple:
    s = spec()
    return tuple(s.get("gun_ok_causes") or ()) if s else config.GUN_OK_CAUSES


def gun_ok_extra() -> str:
    s = spec()
    return str(s.get("gun_ok_extra", "")) if s else "双刀"


def death_causes() -> tuple:
    s = spec()
    return tuple(s.get("death_causes") or ()) if s else ("夜刀", "双刀", "毒杀", "枪杀", "反伤", "梦游二次", "梦游连坐", "放逐", "决斗", "自爆", "白狼王带走")


def night_attribution() -> tuple:
    s = spec()
    return tuple(s.get("night_attribution") or ()) if s else ("夜刀", "双刀", "毒杀", "枪杀")


def forced_actions() -> set:
    s = spec()
    return {k for k, v in (s.get("night_actions") or {}).items() if v.get("forced")} if s else {"wolf_knife", "seer", "medium", "gargoyle", "dream", "nightmare", "gravekeeper"}


def action_handler(name: str) -> str:
    s = spec()
    return str((s.get("night_actions") or {}).get(name, {}).get("handler", "")) if s else ""


def interaction(key: str) -> dict:
    s = spec()
    return dict((s.get("interactions") or {}).get(key) or {}) if s else {}


def sheriff_weight() -> float:
    s = spec()
    return float(s.get("sheriff_weight", 1.5)) if s else config.SHERIFF_WEIGHT


def config_from_spec() -> dict:
    """与 config 同形的常量字典——双轨对照测试用（spec 在场才非空）。"""
    if not spec():
        return {}
    return {"BOARDS": boards(), "WOLF_ROLE_NAMES": wolf_role_names(), "SMALL_WOLF_ROLES": small_wolves(), "WOLF_TEAM_ROLES": wolf_team(), "GOD_ROLE_NAMES": god_roles(), "DETONATE_ROLES": detonate_roles(), "SHERIFF_WEIGHT": sheriff_weight(), "GUN_OK_CAUSES": gun_ok_causes()}


def validate_rules_cards(data) -> list:
    """N22-05 校验：cards 列表、id 唯一、title/summary 非空。"""
    errs: list = []
    cards = (data or {}).get("cards") if isinstance(data, dict) else None
    if not isinstance(cards, list) or not cards:
        return ["cards 缺失或为空"]
    seen: set = set()
    for c in cards:
        if not isinstance(c, dict):
            errs.append("卡非 dict")
            continue
        cid = c.get("id")
        if not cid or cid in seen:
            errs.append(f"卡 id 缺失或重复：{cid!r}")
        seen.add(cid)
        for k in ("title", "summary"):
            if not str(c.get(k) or "").strip():
                errs.append(f"卡 {cid} 缺 {k}")
    return errs


def rules_cards() -> list:
    d = _yaml(CARDS_P)
    return list(d.get("cards") or []) if isinstance(d, dict) and not validate_rules_cards(d) else []


def slang() -> dict:
    d = _yaml(SLANG_P)
    return d if isinstance(d, dict) else {}


def slang_terms() -> dict:
    return {str(t["term"]): t for t in (slang().get("terms") or []) if isinstance(t, dict) and t.get("term")}


def slang_budget(proficiency: float) -> int:
    """C22-09：熟练度 → 单条发言黑话上限（词典缺→不约束＝99）。输入：熟练度 [0,1]；输出：int；不抛。"""
    s = slang()
    if not s:
        return 99
    th = [float(x) for x in (s.get("thresholds") or [0.3, 0.7])]
    cap = s.get("max_per_speech") or {"新手": 0, "熟练": 1, "老手": 2}
    tier = "新手" if proficiency <= th[0] else ("熟练" if proficiency <= th[-1] else "老手")
    return int(cap.get(tier, 1))
