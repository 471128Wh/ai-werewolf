# -*- coding: utf-8 -*-
"""严格状态层：动态属性拒绝 / 未知状态键拒绝 / 全部状态键初始化 / Player.get 白名单 / 死键删除与竞选键登记（F-01/A-01/B-02）。
v21.0 A-03：七域划分（并集＝白名单、无重叠、55 守恒）＋ domain_of 反查＋关键键落域抽查。
v21.0 收口批（1d-02）：to_dict 对 Death/Vote 实例 dict 化——json.dumps 可用。
v21.0 snap-004 层 1（F-01）：状态键 53→55（sheriff 域 +ever_ran_for_sheriff/+pk_candidates）；计数与落域同步。"""
import pytest
from util import make_game
from engine.types import STATE_KEYS
def test_setattr_rejects_unknown_attr():
    g = make_game()
    with pytest.raises(AttributeError):
        g.unknown_field = 1
def test_state_key_rejects_unknown():
    g = make_game()
    with pytest.raises(KeyError):
        g["unknown_key"] = 1
    with pytest.raises(KeyError):
        g.get("unknown_key")
    with pytest.raises(KeyError):
        g.setdefault("unknown_key", [])
def test_all_state_keys_initialized():
    g = make_game()
    none_ok = {"sheriff", "guard_target", "guard_last", "review", "feared_tonight", "fear_last", "dreamer", "dreamer_last", "mech_learned", "mech_guard_target", "mech_poison_target", "knife_second", "witch_save_target", "witch_poison_target", "poison_actor", "wolf_jumper", "sheriff_call", "wolf_plan", "meta_recorded"}  # hunter_gun 已删（F-01）
    for k in STATE_KEYS:
        assert g[k] is not None or k in none_ok, f"状态键 {k} 未初始化"
def test_game_field_not_state_key():
    """deaths/votes 是 Game 字段不是状态键——g["deaths"] 必须抛错。"""
    g = make_game()
    with pytest.raises(KeyError):
        g["deaths"]
def test_player_get_whitelist():
    """Player.get 白名单——拼错键直接报错，绝不静默返回 None。"""
    g = make_game()
    p = g.players[0]
    assert p.get("role") == p.role
    assert p.get("alive") is True
    with pytest.raises(KeyError):
        p.get("roleee")
def test_state_keys_count_55():
    assert len(STATE_KEYS) == 55, "v21.0 STATE_KEYS 必须恰为 55 键（53＋F-01 两键）"
def test_dead_keys_removed_and_election_keys_added():
    """F-01 死键删除；A-01/B-02/F-01(v21) 新键登记。"""
    for k in ("votes_today", "dead_today", "hunter_gun", "detonations_today"):
        assert k not in STATE_KEYS, f"{k} 应已删除/改名"
    for k in ("meta_recorded", "election_state", "election_runners", "detonations_total", "ever_ran_for_sheriff", "pk_candidates"):
        assert k in STATE_KEYS, f"{k} 未登记"
# ── v21.0 A-03：状态键按域拆分 ──
def test_a03_domains_partition_state_keys():
    """A-03：七域并集＝白名单、无重叠、总数守恒 55。"""
    from engine import types as T
    domains = (T.STATE_KEYS_CORE, T.STATE_KEYS_SHERIFF, T.STATE_KEYS_DAY, T.STATE_KEYS_MIND, T.STATE_KEYS_NIGHT, T.STATE_KEYS_WOLF, T.STATE_KEYS_META)
    union = frozenset().union(*domains)
    assert union == frozenset(STATE_KEYS), "域并集必须恰等于白名单"
    assert sum(len(d) for d in domains) == len(union) == 55, "域划分不得重叠、55 键守恒"
def test_a03_domain_of_roundtrip():
    """A-03：domain_of 反查——每键恰属一域；已删死键/未知键 → None；F-01 两键属 sheriff。"""
    from engine import types as T
    for k in STATE_KEYS:
        assert T.domain_of(k) in T._STATE_DOMAINS, k
    assert T.domain_of("votes_today") is None
    assert T.domain_of("hunter_gun") is None
    assert T.domain_of("ever_ran_for_sheriff") == "sheriff" and T.domain_of("pk_candidates") == "sheriff"
def test_a03_domain_membership_spotcheck():
    """A-03：关键键落域抽查。"""
    from engine import types as T
    assert "election_state" in T.STATE_KEYS_SHERIFF and "election_runners" in T.STATE_KEYS_SHERIFF
    assert "_wolf_knife_prefs" in T.STATE_KEYS_WOLF and "knife_second" in T.STATE_KEYS_WOLF
    assert "meta_recorded" in T.STATE_KEYS_META and "eval_meta" in T.STATE_KEYS_META
    assert "night_log" in T.STATE_KEYS_NIGHT and "dreamer" in T.STATE_KEYS_NIGHT
    assert "wolf_channel" in T.STATE_KEYS_WOLF and "wolf_strategy" in T.STATE_KEYS_WOLF
    assert "speeches" in T.STATE_KEYS_DAY and "vote_intent" in T.STATE_KEYS_DAY
    assert "emotions" in T.STATE_KEYS_MIND and "recent_attacks" in T.STATE_KEYS_MIND
    assert "day" in T.STATE_KEYS_CORE and "pending_deaths" in T.STATE_KEYS_CORE
# ── v21.0 收口批（1d-02·A-02 涟漪）──
def test_a02_to_dict_json_dumps_records():
    """A-02 涟漪（1d-02）：to_dict 对 Death/Vote 实例 dict 化——json.dumps 不再 TypeError（正例）；
    手工 dict 记录原样可 dumps（反例/兼容）；空局亦可 dumps（边界）。"""
    import json
    from engine.records import Death, Vote
    g = make_game()
    g.votes.append(Vote(day=1, kind="上警", runners=[1, 2]))
    g.deaths.append(Death(day=1, pid=5, cause="夜刀", role="村民"))
    d = g.to_dict()
    json.dumps(d, ensure_ascii=False)  # 不抛即通过
    assert d["votes"][0]["kind"] == "上警" and d["deaths"][0]["pid"] == 5
    g2 = make_game()
    g2.votes.append({"day": 1, "kind": "放逐", "ballots": {1: 2}, "tally": "2号"})
    assert g2.to_dict()["votes"][0]["ballots"] == {1: 2}
    assert json.loads(json.dumps(make_game().to_dict()))["board_id"] == "classic"
