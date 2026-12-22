# -*- coding: utf-8 -*-
"""D22-10／D22-11 狼队多槽计划与做局（v22.0-snap-007）。
契约：
- pick_strategy(g) -> str：策略按狼队人设打法偏好计分（悍跳/倒钩→切割镀金；深水→深水潜伏；冲锋→死保队友），并列取首项——替换 state 的 rng.choice（D22-10 随机策略＝0；state 初值保留作回退）。
- pick_jumper(g) -> int|None：悍跳位＝能力（wolf_style==悍跳 +2 ＋ aggression）＋板况（存活 AI 知情狼），并列取小座位——替换 rng.choice。
- frame(g, actors) -> {"target","logic","via"}：做局目标＝最近公开攻击过狼队最多的存活好人；logic 按策略（切割镀金→倒钩／死保队友→冲锋／其余→深水）；via 取战术表。
- cui_bono(g, viewer, target) -> dict{pid: 加疑}：好人侧反做局——若 viewer 判 target 为好（信念≤0）且 X 近期公开攻击过 target，则 X 受益加疑（day 侧消费在第13包）。
- apply(g, actors, knife=None) -> dict：写 g["wolf_plan"]（保留 decisions 的 roles；补 knife/fear/jumper/strategy/frame/fake_gold）。
- frame_line(g, viewer) -> str：狼侧做局渲染（prompts 接线在第16包；private._wolf_plan 仍渲染 knife/roles）。
- WolfPlan 数据类（from_dict/to_json）。
零行为变化：无狼队（评测全 AI 也成立）时 pick_* 返回稳定值；不抛。"""
from __future__ import annotations
from dataclasses import asdict, dataclass, field
import config
from engine.types import by_id

FRAME_LOGICS = ("倒钩", "冲锋", "深水")


@dataclass
class WolfPlan:
    day: int
    knife: int | None = None
    fear: int | None = None
    jumper: int | None = None
    strategy: str = ""
    roles: list = field(default_factory=list)
    frame_target: int | None = None
    frame_logic: str = ""
    frame_via: str = ""
    fake_gold: int | None = None

    def to_json(self) -> dict:
        return asdict(self)

    @staticmethod
    def from_dict(d: dict) -> "WolfPlan":
        return WolfPlan(**{k: v for k, v in (d or {}).items() if k in WolfPlan.__dataclass_fields__})


def _informed(g):
    return [q for q in g.players if q.role in config.WOLF_TEAM_ROLES and not q.human]


def pick_strategy(g) -> str:
    """策略按狼队打法偏好计分（替换随机）。输入：g；输出：策略名；不抛。"""
    score = {s["name"]: 0 for s in config.WOLF_STRATEGIES}
    for w in _informed(g):
        pref = (g.personas.get(w.id) or {}).get("wolf_style", "")
        if pref == "悍跳":
            score["切割镀金"] += 2
        elif pref == "深水":
            score["深水潜伏"] += 2
        elif pref == "冲锋":
            score["死保队友"] += 2
        elif pref == "倒钩":
            score["切割镀金"] += 1
    best = max(score.values())
    names = [n for n, v in score.items() if v == best]
    return (names[0] if names else config.WOLF_STRATEGIES[0]["name"]) if config.WOLF_STRATEGIES else ""


def pick_jumper(g) -> int | None:
    """悍跳位＝能力（人设）＋板况（存活 AI 知情狼）。输入：g；输出：座位或 None；不抛。"""
    cands = [q for q in _informed(g) if q.alive]
    if not cands:
        return None

    def ability(q) -> float:
        per = g.personas.get(q.id) or {}
        return (2.0 if per.get("wolf_style") == "悍跳" else 0.0) + float(per.get("aggression", 0.5))

    best = max(ability(q) for q in cands)
    return min(q.id for q in cands if ability(q) == best)


def frame(g, actors) -> dict:
    """做局槽（D22-11）。输入：g/知情狼；输出：{target, logic, via}（无目标 → target None）；不抛。"""
    attacks: dict = {}
    for w in actors:
        for a in g["recent_attacks"].get(w.id, []):
            attacks[a] = attacks.get(a, 0) + 1
    wolves = {w.id for w in actors}
    live = {q.id for q in g.players if q.alive}
    cands = [(pid, n) for pid, n in attacks.items() if pid in live and pid not in wolves]
    if not cands:
        return {"target": None, "logic": "", "via": ""}
    target = max(cands, key=lambda t: (t[1], -t[0]))[0]
    logic = {"切割镀金": "倒钩", "死保队友": "冲锋"}.get(g.get("wolf_strategy") or "", "深水")
    via = config.TACTICS[(target + int(g["day"])) % len(config.TACTICS)] if config.TACTICS else ""
    return {"target": target, "logic": logic, "via": via}


def cui_bono(g, viewer, target) -> dict:
    """好人侧反做局：若 viewer 判 target 为好（信念≤0）且 X 近期公开攻击过 target → X 受益加疑。输出：{X: 0.5}；不抛。"""
    out: dict = {}
    if viewer.role in config.WOLF_ROLE_NAMES or not (1 <= int(target) <= 12):
        return out
    if g.beliefs.get(viewer.id, {}).get(int(target), 0) > 0:
        return out
    for x in g["recent_attacks"].get(int(target), [])[-5:]:
        if x != viewer.id and by_id(g, x).alive:
            out[x] = 0.5
    return out


def apply(g, actors, knife=None) -> dict:
    """写 g["wolf_plan"]：保留 decisions 的 roles，补计划槽。输入：g/知情狼/刀口；输出：dict；不抛。"""
    wp = dict(g.get("wolf_plan") or {})
    fr = frame(g, actors)
    wp.update(day=g["day"], knife=knife, fear=g.get("feared_tonight"), jumper=g.get("wolf_jumper"), strategy=g.get("wolf_strategy") or "", roles=list(wp.get("roles") or []), frame_target=fr["target"], frame_logic=fr["logic"], frame_via=fr["via"], fake_gold=fr["target"])
    g["wolf_plan"] = wp
    return wp


def frame_line(g, viewer) -> str:
    """狼侧做局渲染（仅知情狼、仅本夜）。输入：g/viewer；输出：行串或 ""；不抛。"""
    wp = g.get("wolf_plan") or {}
    if not (isinstance(wp, dict) and wp.get("day") == g["day"] and wp.get("frame_target")):
        return ""
    if viewer.role not in config.WOLF_TEAM_ROLES:
        return ""
    return (f"【做局计划（仅狼队）】目标{wp['frame_target']}号；逻辑：{wp['frame_logic']}；路径：{wp['frame_via']}——"
            "白天发言按此推进，队友发言须与此一致。")
