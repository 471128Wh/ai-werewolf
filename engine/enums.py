# -*- coding: utf-8 -*-
"""S22-01 类型化（v22.0-snap-007）：字符串枚举（py3.10 兼容 StrEnum 垫片——str 子类，与基线字符串常量逐字相等，零行为变化）。
- Role：16 角色；WOLF_ROLES／SMALL_WOLF_ROLES／GOD_ROLES／DETONATE_ROLES 为 frozenset（与 config 同值；加载期自检）。
- Phase：夜／白天。DeathCause：11 死因（与 data/boards/spec.yaml death_causes 同序）。
- ElectionState 四态＋TRANSITIONS（pending→interrupted/done；interrupted→cancelled/done；cancelled/done 终态）；can_transition(a,b)。
- VoteKind：上警／警长／警长PK／放逐／放逐PK。EventKind：S22-03 事件种类。
- DEAD_CONFIG：E-10 死配置登记（删于何包）——登记不删，删除在该文件所属包。
- 契约：纯常量与纯函数；不 import config（避免循环）；不抛。"""
from __future__ import annotations
from enum import Enum

try:
    from enum import StrEnum  # py3.11+
except ImportError:  # py3.10 垫片
    class StrEnum(str, Enum):  # noqa: A001 —— 与 3.11 StrEnum 同形：str() 返回值本身
        def __str__(self) -> str:
            return self.value


class Role(StrEnum):
    SEER = "预言家"
    WITCH = "女巫"
    HUNTER = "猎人"
    GUARD = "守卫"
    IDIOT = "白痴"
    KNIGHT = "骑士"
    GRAVEKEEPER = "守墓人"
    DREAMWEAVER = "摄梦人"
    MEDIUM = "通灵师"
    VILLAGER = "村民"
    WOLF = "狼人"
    WHITE_WOLF_KING = "白狼王"
    WOLF_KING = "狼王"
    NIGHTMARE = "梦魇"
    MECH_WOLF = "机械狼"
    GARGOYLE = "石像鬼"


class Phase(StrEnum):
    NIGHT = "夜"
    DAY = "白天"


class DeathCause(StrEnum):
    NIGHT_KNIFE = "夜刀"
    DOUBLE_KNIFE = "双刀"
    POISON = "毒杀"
    GUN = "枪杀"
    REFLECT = "反伤"
    DREAM_TWICE = "梦游二次"
    DREAM_LINK = "梦游连坐"
    EXILE = "放逐"
    DUEL = "决斗"
    DETONATE = "自爆"
    TAKE = "白狼王带走"


class ElectionState(StrEnum):
    PENDING = "pending"
    INTERRUPTED = "interrupted"
    CANCELLED = "cancelled"
    DONE = "done"


TRANSITIONS: dict[str, frozenset[str]] = {
    "pending": frozenset({"interrupted", "done"}),
    "interrupted": frozenset({"cancelled", "done"}),
    "cancelled": frozenset(),
    "done": frozenset(),
}


def can_transition(a: str, b: str) -> bool:
    """竞选状态机迁移合法性。输入：当前态、目标态；输出：bool；不抛。"""
    return b in TRANSITIONS.get(str(a), frozenset())


class VoteKind(StrEnum):
    RUNUP = "上警"
    SHERIFF = "警长"
    SHERIFF_PK = "警长PK"
    EXILE = "放逐"
    EXILE_PK = "放逐PK"


class EventKind(StrEnum):
    DEATH = "death"
    KNIFE = "knife"
    VOTE = "vote"
    SPEECH = "speech"
    ELECTION = "election"
    DETONATE = "detonate"
    SCHEMA_REJECT = "schema_reject"
    IMMUNE = "immune"
    SHOT = "shot"


WOLF_ROLES = frozenset({Role.WOLF, Role.MECH_WOLF, Role.WHITE_WOLF_KING, Role.WOLF_KING, Role.NIGHTMARE, Role.GARGOYLE})
SMALL_WOLF_ROLES = frozenset({Role.MECH_WOLF.value, Role.GARGOYLE.value})
WOLF_TEAM_ROLES = tuple(sorted(WOLF_ROLES - SMALL_WOLF_ROLES))
GOD_ROLES = frozenset(r for r in Role if r not in WOLF_ROLES and r is not Role.VILLAGER)
DETONATE_ROLES = (Role.WOLF, Role.WHITE_WOLF_KING, Role.WOLF_KING, Role.NIGHTMARE)
DEATH_CAUSES = tuple(c for c in DeathCause)

# E-10 死配置登记（登记不删；删除在所属包）
DEAD_CONFIG: dict[str, str] = {
    "engine/persona.py: render_block 局部变量 tail": "死变量——第17包删",
    "engine/persona.py: RESIDENT_FIELDS／BEHAVIOR_FIELDS／ON_DEMAND_FIELDS": "无消费者——第17包并入 docstring 后删",
    "engine/persona.py: 模块级 _cache": "E-10 去全局——第17包改显式参数",
    "engine/ports.py: get() 模块全局访问器": "E-10 去全局——第15包升 Protocol 后改显式注入",
    "data/speech_examples.yaml": "无消费者——第20包 X22-03 开场白库接入",
    "data/judge_lines.yaml: runup／speech／last_words_rule": "无调用方——第9/10/13包接线",
    "types.Player.role 默认值 '平民'": "从未以默认值生效（座位必装底牌）——登记不改",
}
