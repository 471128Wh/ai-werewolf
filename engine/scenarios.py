# -*- coding: utf-8 -*-
"""N22-12 场景模板库（v22.0-snap-007，P1）：data/scenarios/*.yaml ≥20（第6包在场）＋校验＋构造器。
契约（不抛；未知场景 → 原样新局并记 eval_meta.scenario_error）：
- load_scenarios() -> {name: dict}；names() -> list；validate(name) -> list[str]。
- build(name, board_id=None, human_seat=None, seed=None) -> Game：new_game 后按场景应用：board／roles{seat: role}／beliefs／wolf_strategy／
  sheriff／election_state／speeches／deaths{seat,cause,day}／checks{actor,target,result}；g["board"] 随 roles 重建。
消费：scripts/selfplay.py --scenario；web /api/scenarios。"""
from __future__ import annotations
import pathlib
import yaml
import config
from engine import state, workshop
ROOT = pathlib.Path(__file__).resolve().parents[1]
SCENARIOS_DIR = ROOT / "data" / "scenarios"
def load_scenarios() -> dict:
    """读取全部场景（缺目录 → {}；坏文件跳过）。"""
    out: dict = {}
    if not SCENARIOS_DIR.exists():
        return out
    for p in sorted(list(SCENARIOS_DIR.glob("*.yaml")) + list(SCENARIOS_DIR.glob("*.yml"))):  # 两种扩展名都收
        try:
            d = yaml.safe_load(p.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001 —— 坏场景不阻塞加载
            continue
        if isinstance(d, dict) and (d.get("name") or d.get("id")):
            out[str(d.get("name") or d["id"])] = d  # N22-12：第 6 包场景以 id 命名
    return out
def names() -> list:
    return sorted(load_scenarios())
def validate(name: str) -> list:
    sc = load_scenarios().get(name)
    if sc is None:
        return ["场景不存在"]
    sc = dict(sc)
    sc.setdefault("name", name)  # N22-12：第 6 包场景以 id 命名——校验前补 name
    return workshop.validate_scenario(sc)
def build(name: str, board_id=None, human_seat=None, seed=None):
    """按场景构造对局。输入：场景名、可选板/人类座位/种子；输出：Game；未知场景 → 原样新局（记 scenario_error）。"""
    sc = load_scenarios().get(name)
    bid = board_id or (sc or {}).get("board") or "classic"
    if bid not in config.BOARDS:  # 未知板回退 classic（不依赖 state 是否暴露 config）
        bid = "classic"
        bid = "classic"
    g = state.new_game(board_id=bid, human_seat=human_seat, rotation_seed=seed)
    if sc is None:
        g.setdefault("eval_meta", {})["scenario_error"] = f"场景不存在 {name}"
        return g
    for k, role in ((sc.get("roles") or {}).items()):
        try:
            seat = int(k)
        except (TypeError, ValueError):
            continue
        p = next((q for q in g.players if q.id == seat), None)
        if p is not None:
            p.role = str(role)
    g["board"] = [p.role for p in g.players]
    for holder, tgt in (sc.get("beliefs") or {}).items():
        for t, v in (tgt or {}).items():
            try:
                g.beliefs.setdefault(int(holder), {})[int(t)] = int(v)
            except (TypeError, ValueError):
                continue
    if sc.get("wolf_strategy"):
        g["wolf_strategy"] = str(sc["wolf_strategy"])
    if sc.get("sheriff") is not None:
        g["sheriff"] = int(sc["sheriff"])
    if sc.get("election_state"):
        g["election_state"] = str(sc["election_state"])
    for s in sc.get("speeches") or []:
        g["speeches"].append({"day": int(s.get("day", 1)), "pid": int(s.get("pid")), "text": str(s.get("text", "")), "tag": s.get("tag", "发言")})
    for d in sc.get("deaths") or []:
        p = next((q for q in g.players if q.id == int(d.get("seat"))), None)
        if p is not None:
            p.alive = False
            g.deaths.append({"day": int(d.get("day", 1)), "pid": p.id, "cause": str(d.get("cause", "放逐")), "role": p.role, "actor": None})
    for c in sc.get("checks") or []:
        g["night_log"].append({"night": int(c.get("night", 1)), "kind": "验", "target": int(c.get("target")), "actor": int(c.get("actor")), "result": str(c.get("result", "好人"))})
    g.setdefault("eval_meta", {})["scenario"] = name
    return g
