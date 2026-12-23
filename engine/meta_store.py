# -*- coding: utf-8 -*-
"""跨局档案的读写层（自 engine/meta.py 拆出）：档案路径 DATA／热缓存开关与缓存（HOT_CACHE/_CACHE）／Result／UnitOfWork／_mtime／_load／save／档案键 pkey。调用方与测试经 engine.meta 门面取用，签名不变。"""
from __future__ import annotations
import copy
import json
import pathlib
from dataclasses import dataclass
import config
from engine.types import by_id
from engine import database, learning


def _data():
    """档案路径：调用时读门面 engine.meta 的 DATA（测试用 monkeypatch.setattr(meta, "DATA", tmp) 重绑门面属性，
    门面的重导出感知不到重绑）；门面未加载时回退本模块的 DATA。热路径只多一次 sys.modules 查找。"""
    import sys
    return getattr(sys.modules.get("engine.meta"), "DATA", DATA)


DATA = pathlib.Path(__file__).resolve().parents[1] / "data" / "meta.json"


HOT_CACHE = False  # R22-02 开关：默认 False＝旧路径（每次读盘）；零行为变化


_CACHE: dict = {}  # {str(_data()): (mtime_ns, data)}——仅 HOT_CACHE=True 时使用


@dataclass(frozen=True)
class Result:
    """R22-02 Result 类型：ok／value／error（替代静默异常；不抛）。"""
    ok: bool
    value: object = None
    error: str = ""


class UnitOfWork:
    """R22-02 最小可逆：收集对跨局档案的修改，commit 时统一 save（写盘一次）。
    契约：get/set 只改内存；commit() -> Result（无修改→value 0；写盘失败→ok False 带错误摘要）；不抛。"""
    def __init__(self, data: dict | None = None) -> None:
        self.data = data if data is not None else _load()
        self.dirty = False

    def get(self, key, default=None):
        return self.data.get(key, default)

    def set(self, key, value) -> None:
        self.data[key] = value
        self.dirty = True

    def commit(self) -> Result:
        if not self.dirty:
            return Result(True, 0)
        try:
            save(self.data)
        except Exception as e:  # noqa: BLE001 —— 写盘失败回 Result，不静默
            return Result(False, None, str(e)[:80])
        return Result(True, 1)


def _mtime() -> int:
    return _data().stat().st_mtime_ns if _data().exists() else -1


def _load() -> dict:
    if _data().exists():
        if HOT_CACHE:
            c = _CACHE.get(str(_data()))
            if c and c[0] == _mtime():
                return copy.deepcopy(c[1])
        try:
            d = json.loads(_data().read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001 —— 坏档案不致命：回空档案
            return {}
        if HOT_CACHE:
            _CACHE[str(_data())] = (_mtime(), copy.deepcopy(d))
        return d
    return {}


def save(data: dict) -> None:
    _data().parent.mkdir(parents=True, exist_ok=True)
    _data().write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    if HOT_CACHE:
        _CACHE[str(_data())] = (_mtime(), copy.deepcopy(data))


def pkey(g, p):
    """档案键 = 人设名；人类/无人设 → None（不进档案）。"""
    per = g.personas.get(p.id) or {}
    return per.get("name")
