# -*- coding: utf-8 -*-
"""N22-16／N22-05 工坊与规则速查数据层（v22.0-snap-007，P2）：板子校验器＋人设编辑器 schema 校验＋规则卡读取。
契约（零 LLM、不抛）：
- validate_board(board) -> list[str]：name/gods/wolves/night_order 必填；gods ≥1（Z-15 口径：无神职板开局即判狼胜）；wolves ≥1；
  gods+wolves ≤12；night_order 非空且动作均在 night.NIGHT_HANDLERS；gods 内无重复。
- validate_persona(card) -> list[str]：schema 校验（engine.persona.validate_card）＋aggression ∈[0,1]。
- validate_scenario(sc) -> list[str]：name 必填；board 在 config.BOARDS；roles 座位 1..12。
- rules_cards() -> list[dict]：data/rules_cards.yaml（R22-01；容忍 list／{"cards": [...]}／{id: {...}} 三种排版）。"""
from __future__ import annotations
import pathlib
import yaml
import config

ROOT = pathlib.Path(__file__).resolve().parents[1]
RULES_CARDS = ROOT / "data" / "rules_cards.yaml"


def validate_board(board: dict) -> list:
    """板子校验。输入：候选板子；输出：错误列表；不抛。"""
    errs: list = []
    if not isinstance(board, dict):
        return ["板子非 dict"]
    for k in ("name", "gods", "wolves", "night_order"):
        if k not in board:
            errs.append(f"缺字段 {k}")
    gods, wolves, order = board.get("gods") or [], board.get("wolves") or [], board.get("night_order") or []
    if not gods:
        errs.append("至少一个神职（无神职板开局即判狼胜——Z-15 口径）")
    if not wolves:
        errs.append("至少一个狼")
    if len(gods) + len(wolves) > 12:
        errs.append(f"神狼合计 {len(gods) + len(wolves)} > 12")
    if len(set(gods)) != len(gods):
        errs.append("gods 内重复")
    if not order:
        errs.append("night_order 为空")
    else:
        from engine import night
        for act in order:
            if act not in night.NIGHT_HANDLERS:
                errs.append(f"夜间动作无处理器 {act}")
    return errs


def validate_persona(card: dict) -> list:
    """人设校验：schema＋aggression 值域。输入：卡；输出：错误列表；不抛。"""
    from engine import persona
    errs = list(persona.validate_card(card))
    a = (card or {}).get("aggression")
    if a is not None and (not isinstance(a, (int, float)) or isinstance(a, bool) or not (0 <= a <= 1)):
        errs.append("aggression 不在 [0,1]")
    return errs


def validate_scenario(sc: dict) -> list:
    """场景校验：name／board／roles 座位。输入：场景；输出：错误列表；不抛。"""
    errs: list = []
    if isinstance(sc, str):  # N22-16：允许传场景名——按场景库解析后再校验
        from engine import scenarios as _scn
        sc = _scn.load_scenarios().get(sc)
        if sc is None:
            return ["场景不存在"]
    if not isinstance(sc, dict) or not (sc.get("name") or sc.get("id")):  # N22-16：第 6 包场景以 id 命名——有 id 即可
        return ["场景缺 name"]
    if sc.get("board") not in config.BOARDS:
        errs.append(f"板子不存在 {sc.get('board')}")
    for k in (sc.get("roles") or {}):
        try:
            seat = int(k)
        except (TypeError, ValueError):
            seat = -1
        if not (1 <= seat <= 12):
            errs.append(f"角色座位越界 {k}")
    return errs


def rules_cards() -> list:
    """规则卡列表（R22-01 数据源）；缺文件 → []。"""
    if not RULES_CARDS.exists():
        return []
    try:
        raw = yaml.safe_load(RULES_CARDS.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 —— 坏文件回空
        return []
    if isinstance(raw, dict) and isinstance(raw.get("cards"), list):
        return list(raw["cards"])
    if isinstance(raw, dict):
        return [dict(v, id=k) if isinstance(v, dict) else {"id": k, "text": str(v)} for k, v in raw.items()]
    return list(raw) if isinstance(raw, list) else []
