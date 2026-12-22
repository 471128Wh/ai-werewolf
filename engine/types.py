# -*- coding: utf-8 -*-
"""严格状态层。三层严格：① slots 禁动态属性 ② __setattr__ 字段白名单 ③ 状态键白名单。
v1.2（F-01/B-02/A-01）：删死键 votes_today/dead_today/hunter_gun；detonations_today 改局级 detonations_total（G-7）；
新增 meta_recorded（B-02 幂等）、election_state/election_runners（A-01 竞选状态机）。
v21.0 A-03：键按域拆分（core/sheriff/day/mind/night/wolf/meta 七域）——STATE_KEYS＝各域并集；模块加载自检域不重叠；domain_of 反查。
v21.0 收口批（1d-02/1d-07）：to_dict 对 Death/Vote 实例 dict 化（A-02 涟漪）；domain_of 补返回注解（B-71）。
v21.0 snap-004（B-87）：domain_of 补 key 参数注解。
v21.0 snap-004 层 1（F-01·G-9 读法 B）：sheriff 域新增 ever_ran_for_sheriff 与 pk_candidates；键数 55。
v22.0-snap-007（S22-01）：七域键改由 TypedDict 注解生成（StateX.__annotations__ → STATE_KEYS_X）——类型即白名单单源；
55 键守恒由加载期自检保证（test_state_keys_count_55 同口径）。
v22.0-snap-007（Z-26）：docstring 域列表更正——knife_second 属 wolf 域（机械狼双刀第二刀），不在 night 域。"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import TypedDict

# ───────────────────────── Player ─────────────────────────
_P_GET_WHITELIST = frozenset({"id", "role", "human", "name", "alive", "flags"})


@dataclass(slots=True)
class Player:
    id: int
    role: str = "平民"
    human: bool = False
    name: str = ""
    alive: bool = True
    flags: dict = field(default_factory=dict)  # 技能状态：药/守/枪/决斗/翻牌

    def get(self, key, default=None):
        """白名单访问：拼错键直接报错，绝不静默返回 None。"""
        if key not in _P_GET_WHITELIST:
            raise KeyError(f"Player 没有字段 {key!r}——白名单（拼错键报错，不返回 None）")
        return getattr(self, key, default)


Player._VALID = {"id", "role", "human", "name", "alive", "flags"}


def _make_strict(cls):
    def __setattr__(self, key, value):
        if key not in cls._VALID:
            raise AttributeError(f"{cls.__name__} 没有字段 {key!r}——严格层（全 Python 版本）")
        object.__setattr__(self, key, value)
    cls.__setattr__ = __setattr__
    return cls


_make_strict(Player)


# ───────────────────────── Game ─────────────────────────
# ── S22-01：状态键七域 TypedDict（类型即白名单；各域 frozenset 由注解生成）──
class StateCore(TypedDict, total=False):
    day: int
    phase: str
    board: list
    first_night_done: bool
    pending_deaths: list
    day_ended: bool
    detonations_total: int


class StateSheriff(TypedDict, total=False):
    sheriff: int | None
    sheriff_flow: list
    sheriff_election_done: bool
    sheriff_call: int | None
    election_state: str
    election_runners: list
    ever_ran_for_sheriff: dict  # F-01（G-9 读法 B）：是否上过警
    pk_candidates: list  # F-01：对决台名单


class StateDay(TypedDict, total=False):
    speeches: list
    speech_dir: str
    vote_intent: dict
    duel_used: bool
    phrase_counts: dict


class StateMind(TypedDict, total=False):
    emotions: dict
    opponent_reads: dict
    memory_notes: dict
    recent_attacks: dict


class StateNight(TypedDict, total=False):
    night_log: list
    guard_target: int | None
    guard_last: int | None
    guard_blocked: bool
    mech_guard_target: int | None
    mech_guard_used: bool
    witch_save_target: int | None
    witch_poison_target: int | None
    poison_actor: int | None
    witch_used: dict
    mech_poison_target: int | None
    mech_poison_used: bool
    feared_tonight: int | None
    fear_last: int | None
    dreamer: int | None
    dreamer_last: int | None
    dream_twice: bool
    mech_learned: str | None
    mech_learn_night: int
    mech_double_used: bool


class StateWolf(TypedDict, total=False):
    wolf_channel: list
    wolf_tactic_log: list
    _wolf_knife_prefs: list
    knife_second: int | None  # wolf 域：机械狼双刀第二刀（Z-26 更正）
    wolf_plan: dict | None
    knife_results: list
    wolf_strategy: str
    wolf_jumper: int | None


class StateMeta(TypedDict, total=False):
    meta_recorded: str | None
    review: object
    eval_meta: dict


STATE_KEYS_CORE = frozenset(StateCore.__annotations__)
STATE_KEYS_SHERIFF = frozenset(StateSheriff.__annotations__)
STATE_KEYS_DAY = frozenset(StateDay.__annotations__)
STATE_KEYS_MIND = frozenset(StateMind.__annotations__)
STATE_KEYS_NIGHT = frozenset(StateNight.__annotations__)
STATE_KEYS_WOLF = frozenset(StateWolf.__annotations__)
STATE_KEYS_META = frozenset(StateMeta.__annotations__)

_STATE_DOMAINS = {
    "core": STATE_KEYS_CORE,
    "sheriff": STATE_KEYS_SHERIFF,
    "day": STATE_KEYS_DAY,
    "mind": STATE_KEYS_MIND,
    "night": STATE_KEYS_NIGHT,
    "wolf": STATE_KEYS_WOLF,
    "meta": STATE_KEYS_META,
}

# 域不重叠自检（模块加载即校验——重叠即炸，不等到 audit）
assert sum(len(s) for s in _STATE_DOMAINS.values()) == len(frozenset().union(*_STATE_DOMAINS.values())), \
    "A-03：状态键域划分重叠"

STATE_KEYS = frozenset().union(*_STATE_DOMAINS.values())  # 白名单＝各域并集（55 键）
assert len(STATE_KEYS) == 55, f"S22-01：55 键守恒破坏（{len(STATE_KEYS)}）"


def domain_of(key: str) -> str | None:
    """反查键所属域（audit/文档用）；不在白名单 → None。"""
    for name, s in _STATE_DOMAINS.items():
        if key in s:
            return name
    return None


@dataclass(slots=True)
class Game:
    players: list = field(default_factory=list)
    board_id: str = "classic"
    winner: str | None = None
    votes: list = field(default_factory=list)  # [{day,kind,ballots,tally,call,caller}]
    deaths: list = field(default_factory=list)  # [{day,pid,cause,role,actor}]
    beliefs: dict = field(default_factory=dict)  # {holder_id:{target_id:分}}
    belief_reasons: dict = field(default_factory=dict)  # {holder_id:{target_id:理由}}
    personas: dict = field(default_factory=dict)  # {pid: 人设dict}
    _state: dict = field(default_factory=dict)  # 白名单状态槽
    _index: dict = field(default_factory=dict)  # pid→Player 缓存

    # ── dict 访问层：状态键白名单 ──
    def __getitem__(self, key):
        if key not in STATE_KEYS:
            raise KeyError(f"Game 没有状态键 {key!r}——严格层（补进 STATE_KEYS 或改用属性）")
        return self._state.get(key)

    def __setitem__(self, key, value):
        if key not in STATE_KEYS:
            raise KeyError(f"Game 没有状态键 {key!r}——严格层（补进 STATE_KEYS 或改用属性）")
        self._state[key] = value

    def get(self, key, default=None):
        if key not in STATE_KEYS:
            raise KeyError(f"Game 没有状态键 {key!r}——严格层")
        return self._state.get(key, default)

    def setdefault(self, key, default=None):
        if key not in STATE_KEYS:
            raise KeyError(f"Game 没有状态键 {key!r}——严格层")
        return self._state.setdefault(key, default)

    def pop(self, key, *default):
        if key not in STATE_KEYS:
            raise KeyError(f"Game 没有状态键 {key!r}——严格层")
        return self._state.pop(key, *default)

    def __delitem__(self, key):
        if key not in STATE_KEYS:
            raise KeyError(f"Game 没有状态键 {key!r}——严格层")
        del self._state[key]

    # ── 导出（复盘/存档用）──
    def to_dict(self) -> dict:
        return {
            "board_id": self.board_id,
            "winner": self.winner,
            "votes": [dict(v) if hasattr(v, "keys") else v for v in self.votes],  # A-02 涟漪（1d-02）
            "deaths": [dict(d) if hasattr(d, "keys") else d for d in self.deaths],  # A-02 涟漪（1d-02）
            "beliefs": self.beliefs,
            "belief_reasons": self.belief_reasons,
            "personas_map": {str(pid): (per or {}).get("name", "") for pid, per in self.personas.items()},
            "players": [{"id": p.id, "role": p.role, "human": p.human, "name": p.name, "alive": p.alive, "flags": p.flags} for p in self.players],
            "state": {k: v for k, v in self._state.items() if k != "review"},
        }


Game._VALID = {"players", "board_id", "winner", "votes", "deaths", "beliefs", "belief_reasons", "personas", "_state", "_index"}
_make_strict(Game)


# ───────────────────────── 工具 ─────────────────────────
def by_id(g: Game, pid: int) -> Player:
    """按座位号取 Player；找不到立即报错，绝不静默返回 None。"""
    p = g._index.get(pid)
    if p is None:
        for q in g.players:  # 索引自愈：缓存未命中时线性扫回填
            if q.id == pid:
                g._index[pid] = q
                return q
        raise KeyError(f"没有 {pid} 号玩家")
    return p


def is_ai(g: Game, pid: int) -> bool:
    return not by_id(g, pid).human
