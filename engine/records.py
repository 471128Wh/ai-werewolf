# -*- coding: utf-8 -*-
"""无源件补写（v3.15 M-01）｜契约来源：消费方 night.py／day.py（写 Death／Vote）＋测试（test_records／test_types／test_review／scoring.archive_view）。
对局记录数据类 Death／Vote：dataclass＋Mapping 协议——[] 读／.get()／属性读／keys() 使 dict(d) 成立／可写 d["badge"]。
值为 None 的可选字段不进 keys()（dict(d) 只含已落字段）。"""
from __future__ import annotations
from collections.abc import Mapping
from dataclasses import dataclass, fields


class _Record(Mapping):
    """Mapping 协议：字段名即键；拼错键报错（不静默）。"""

    def _names(self) -> list:
        return [f.name for f in fields(self)]

    def __getitem__(self, key):
        if key not in self._names():
            raise KeyError(f"{type(self).__name__} 没有字段 {key!r}")
        return getattr(self, key)

    def __setitem__(self, key, value) -> None:
        if key not in self._names():
            raise KeyError(f"{type(self).__name__} 没有字段 {key!r}")
        setattr(self, key, value)

    def get(self, key, default=None):
        try:
            return self[key]
        except KeyError:
            return default

    def keys(self) -> list:
        return [n for n in self._names() if getattr(self, n) is not None]

    def __iter__(self):
        return iter(self.keys())

    def __len__(self) -> int:
        return len(self.keys())


@dataclass
class Death(_Record):
    day: int
    pid: int
    cause: str
    role: str
    actor: int | None = None
    badge: dict | None = None
    note: str | None = None


@dataclass
class Vote(_Record):
    day: int
    kind: str
    ballots: dict | None = None
    tally: str | None = None
    runners: list | None = None
    call: int | None = None
    caller: int | None = None
    round: int | None = None
