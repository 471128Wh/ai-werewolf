# -*- coding: utf-8 -*-
"""A-02：Death/Vote 数据类——兼容读写、写入侧产出、序列化。
v21.0 收口批 1d-11：import 口径统一 `from util import`（Q-15 细则）。"""
from __future__ import annotations
from engine import night
from engine.records import Death, Vote
from util import make_game
def test_a02_death_dict_compat():
    """Death：[] 与 get 与 [] 写、属性读四路兼容。"""
    d = Death(day=1, pid=5, cause="夜刀", role="村民")
    assert d["pid"] == 5 and d.get("cause") == "夜刀"
    d["badge"] = {"decision": "撕徽", "target": None}
    assert d.badge["decision"] == "撕徽"
    assert d.get("actor") is None
def test_a02_vote_dict_compat():
    """Vote：[] 与 get 兼容；可 None 字段 get 返回 None。"""
    v = Vote(day=1, kind="上警", runners=[1, 2])
    assert v["kind"] == "上警" and v.get("ballots") is None
    v["tally"] = "平票"
    assert v.tally == "平票"
def test_a02_keys_and_dict_conversion():
    """keys() 使 dict(d) 成立——存档/导出 JSON 友好。"""
    d = Death(day=2, pid=3, cause="毒杀", role="预言家", actor=7)
    dd = dict(d)
    assert dd == {"day": 2, "pid": 3, "cause": "毒杀", "role": "预言家", "actor": 7}
    v = Vote(day=1, kind="放逐", ballots={1: 2}, tally="x")
    vv = dict(v)
    assert vv["ballots"] == {1: 2} and vv["tally"] == "x"
def test_a02_engine_writes_death_instance():
    """引擎写入侧产出 Death 实例（night._resolve 路径）。"""
    g = make_game()
    vill = next(p for p in g.players if p.role == "村民")
    g["day"] = 1
    g["_wolf_knife_prefs"] = [vill.id]
    night._resolve(g, None)
    d = g.deaths[-1]
    assert isinstance(d, Death)
    assert d["cause"] == "夜刀" and d["pid"] == vill.id
def test_a02_mixed_list_tolerance():
    """list 内混用 dict（测试手工追加）与 Death（引擎产出）均合法。"""
    g = make_game()
    g.deaths.append({"day": 1, "pid": 9, "cause": "放逐", "role": "村民"})
    vill = next(p for p in g.players if p.role == "村民" and p.alive)
    g["day"] = 1
    g["_wolf_knife_prefs"] = [vill.id]
    night._resolve(g, None)
    assert isinstance(g.deaths[0], dict) and isinstance(g.deaths[-1], Death)
    assert g.deaths[0]["cause"] == "放逐" and g.deaths[-1]["cause"] == "夜刀"
