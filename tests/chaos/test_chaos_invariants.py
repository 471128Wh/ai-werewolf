# -*- coding: utf-8 -*-
"""混沌（N22-08）：不变量校验器对扰动与整局的鲁棒性。"""
import random
import pytest
from util import make_game
from engine import invariants, state, ports
import scripts.smoke as smoke
def _chk():
    if not hasattr(invariants, "check"):
        pytest.skip("invariants.check 未在位（首跑地图：未验·待核）")
    return invariants.check
def test_chaos_full_fake_game_zero_violations():
    ports.install_fake(smoke.FakeDecider())
    try:
        for bid in ("classic", "mech", "dream"):
            g = make_game(bid, seed=1)
            state.run_game(g, None)
            assert _chk()(g) == [], f"板{bid}整局出现不变量违规"
    finally:
        ports.reset()
def test_chaos_injected_violations_detected():
    g = make_game("classic", seed=1)
    assert _chk()(g) == []
    g["election_state"] = "bogus"
    g.votes.append({"day": 1, "kind": "放逐", "ballots": {1: 1, 2: 1}, "tally": "1号"})
    g.deaths.append({"day": 1, "pid": 99, "cause": "夜刀", "role": "村民"})
    errs = _chk()(g)
    assert {"I02", "I06"} <= {e.split()[0] for e in errs} and any("99" in e for e in errs)
def test_chaos_random_valid_writes_keep_invariants():
    rng = random.Random(3)
    vals = {"election_state": "pending", "speech_dir": "左", "sheriff": None, "sheriff_call": None, "feared_tonight": None, "dreamer": None}
    for seed in (1, 2, 3):
        g = make_game(("classic", "mech", "gargoyle")[seed - 1], seed=seed)
        for _ in range(20):
            k = rng.choice(list(vals))
            g[k] = rng.randint(1, 12) if k == "sheriff" else vals[k]
        assert _chk()(g) == []
