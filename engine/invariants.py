# -*- coding: utf-8 -*-
"""N22-08 对局不变量校验器（v22.0-snap-007，P1）：check_invariants——每条一例（tests/contracts）。
契约（纯函数、零 LLM、只读、不抛）：
- INVARIANTS：[(id, fn(g) -> list[str])]；check(g) -> list[str]（全部通过 → []）；check_many(games) -> {局号: [...]}。
- 不变量：I01 死亡记录座位在座且身份一致；I02 票目标在座且不投自己；I03 警徽持有者在座；I04 相位合法且天数 ≥0；
  I05 女巫药量 ∈{0,1} 且与 witch_used 一致；I06 竞选状态四态；I07 狼队计划角色均为知情狼；I08 发言座位在座且标签在册；
  I09 信念尺度 0..BIAS_CEIL；I10 pending_deaths 不重复。
- 存档校验：python -m engine.invariants 存档.json（Game.to_dict 格式；dict 化记录同样可读）——exit code 非零即红。"""
from __future__ import annotations
import json
import pathlib
import re
import sys
import config
from engine import recall
from engine.types import STATE_KEYS

TAGS = ("发言", "警上发言", "警长PK", "PK", "遗言", "翻牌发言", "警徽流")
ELECTION_STATES = ("pending", "interrupted", "cancelled", "done")
_ROLE_KINDS = ("放逐", "放逐PK", "警长", "警长PK")
_PID = re.compile(r"^(\d+)\s*号\s*=")


def _ids(g) -> set:
    return {p.id for p in g.players}


def _role(g, pid):
    return next((p.role for p in g.players if p.id == pid), None)


def _as_dict(v) -> dict:
    d = dict(v) if hasattr(v, "keys") else v
    return d if isinstance(d, dict) else {}


def i01_deaths(g) -> list:
    ids, out = _ids(g), []
    for d in g.deaths:
        d = _as_dict(d)
        pid = d.get("pid")
        if pid not in ids:
            out.append(f"I01 死亡记录座位越界 {pid}")
        elif d.get("role") and _role(g, pid) != d["role"]:
            out.append(f"I01 {pid}号死因记录身份 {d['role']}≠玩家 {_role(g, pid)}")
    return out


def i02_votes(g) -> list:
    ids, out = _ids(g), []
    for v in g.votes:
        d = _as_dict(v)
        if d.get("kind") not in _ROLE_KINDS:
            continue
        for vid, t in (d.get("ballots") or {}).items():
            if vid not in ids or t not in ids:
                out.append(f"I02 {d.get('kind')} 票座位越界 {vid}→{t}")
            if vid == t:
                out.append(f"I02 {vid}号投自己")
    return out


def i03_sheriff(g) -> list:
    s = g.get("sheriff")
    return [] if s is None or s in _ids(g) else [f"I03 警徽持有者不在座 {s}"]


def i04_phase(g) -> list:
    out = []
    if g.get("phase") not in ("夜", "白天"):
        out.append(f"I04 相位非法 {g.get('phase')!r}")
    if int(g.get("day") or 0) < 0:
        out.append("I04 天数为负")
    return out


def i05_witch_flags(g) -> list:
    out, used = [], g.get("witch_used") or {}
    for p in g.players:
        if p.role != "女巫":
            continue
        for k in ("antidote", "poison"):
            v = p.flags.get(k)
            if v not in (0, 1):
                out.append(f"I05 女巫 {k} 药量非 0/1：{v}")
            elif (v == 0) != bool(used.get(k)):
                out.append(f"I05 女巫 {k} 药量与 witch_used 不一致")
    return out


def i06_election_state(g) -> list:
    s = g.get("election_state")
    return [] if s in ELECTION_STATES else [f"I06 竞选状态非法 {s!r}"]


def i07_wolf_plan(g) -> list:
    wp = g.get("wolf_plan")
    if not isinstance(wp, dict):
        return []
    out = []
    for line in wp.get("roles") or []:
        m = _PID.match(str(line))
        if not m:
            out.append(f"I07 狼队计划角色行无法解析 {str(line)[:20]}")
            continue
        pid = int(m.group(1))
        if _role(g, pid) not in config.WOLF_TEAM_ROLES:
            out.append(f"I07 狼队计划含非知情狼 {pid}号")
    return out


def i08_speeches(g) -> list:
    ids, out = _ids(g), []
    for s in g.get("speeches") or []:
        if s.get("pid") not in ids:
            out.append(f"I08 发言座位越界 {s.get('pid')}")
        if s.get("tag") is not None and s.get("tag") not in TAGS:
            out.append(f"I08 发言标签未登记 {s.get('tag')!r}")
    return out


def i09_beliefs(g) -> list:
    out = []
    for holder, tgt in (g.beliefs or {}).items():
        for t, v in (tgt or {}).items():
            if not isinstance(v, (int, float)) or not (0 <= v <= recall.BIAS_CEIL):
                out.append(f"I09 信念越界 {holder}→{t}: {v}")
    return out


def i10_pending_unique(g) -> list:
    seen, out = set(), []
    for e in g.get("pending_deaths") or []:
        pid = _as_dict(e).get("pid")
        if pid in seen:
            out.append(f"I10 pending_deaths 重复 {pid}")
        seen.add(pid)
    return out


INVARIANTS: tuple = (("I01", i01_deaths), ("I02", i02_votes), ("I03", i03_sheriff), ("I04", i04_phase), ("I05", i05_witch_flags), ("I06", i06_election_state), ("I07", i07_wolf_plan), ("I08", i08_speeches), ("I09", i09_beliefs), ("I10", i10_pending_unique))


def check(g) -> list:
    """逐条校验。输入：Game；输出：违规串列表（空＝通过）；不抛。"""
    errs: list = []
    for _id, fn in INVARIANTS:
        try:
            errs += fn(g)
        except Exception as e:  # noqa: BLE001 —— 校验器不抛：异常本身即违规
            errs.append(f"{_id} 校验异常 {str(e)[:40]}")
    return errs


check_invariants = check


def check_many(games: list) -> dict:
    return {i: check(g) for i, g in enumerate(games or [], 1)}


def _game_from_dict(d: dict):
    """Game.to_dict（或 postgame --save 存档）→ 可校验的 Game。"""
    from engine.types import Game, Player
    g = Game(board_id=d.get("board_id", "classic"), winner=d.get("winner"))
    g.votes = list(d.get("votes") or [])
    g.deaths = list(d.get("deaths") or [])
    g.beliefs = {int(k): dict(v) for k, v in (d.get("beliefs") or {}).items()}
    g.belief_reasons = {int(k): dict(v) for k, v in (d.get("belief_reasons") or {}).items()}
    for pd in d.get("players") or []:
        p = Player(id=int(pd["id"]), role=pd.get("role", "平民"), human=bool(pd.get("human")), name=str(pd.get("name", "")), alive=bool(pd.get("alive", True)), flags=dict(pd.get("flags") or {}))
        g.players.append(p)
        g._index[p.id] = p
    for k, v in (d.get("state") or {}).items():
        if k in STATE_KEYS:
            g[k] = v
    return g


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 0
    d = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
    errs = check(_game_from_dict(d))
    print("\n".join(errs) if errs else "✓ 不变量全部通过")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
