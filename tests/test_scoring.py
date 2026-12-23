# -*- coding: utf-8 -*-
"""E-01 九维硬指标：四维公式每维正/反/缺数据三例；clamp；旧存档缺字段→50；九维 9/9 真算；counters；四维明细。"""
from engine import scoring, review


def _arch(roles=None, **kw):
    players = [{"pid": i, "persona": f"P{i}", "role": "村民", "human": False} for i in range(1, 13)]
    for pid, r in (roles or {}).items():
        players[pid - 1]["role"] = r
    return scoring.GameArchive(winner="好人", players=players, deaths=[], reads={}, **kw)


def _sp(pid, text, day=1):
    return {"pid": pid, "day": day, "tag": "发言", "text": text}

_GOOD = "我觉得3号发言矛盾。他先说保人后又改票，票型不符。所以今天我投3号，别分票。"


def test_e01_speech_dim_three_cases():
    """发言维度：三段适中（正例，≥90）；一段且含百分比（反例，<60）；无发言（缺数据，50）。"""
    a = _arch(speeches=[_sp(1, _GOOD)] * 3)
    assert scoring.speech_score(a, 1) >= 90
    b = _arch(speeches=[_sp(1, "我60%确定他是狼。")])
    assert scoring.speech_score(b, 1) < 60
    assert scoring.speech_score(_arch(), 1) == 50.0


def test_e01_team_dim_three_cases():
    """协作维度：知情狼参与全部集体刀（正例，100）；机械狼不适用（50）；好人跟归票（100）／无归票（50）。"""
    a = _arch(roles={2: "狼人", 3: "机械狼", 4: "村民"}, night_log=[{"night": 1, "kind": "刀", "target": 9, "by": [2]}, {"night": 2, "kind": "刀", "target": 8, "by": [2]}])
    assert scoring.team_score(a, 2) == 100.0, "知情狼刀口一致率 100（E-01#7 金丝雀：狼分支）"
    assert scoring.team_score(a, 3) == 50.0, "互不知晓者不参与集体刀——不适用"
    # v22.0-snap-007 修订：第二天 4 号票 5→7（原数据与"跟归票 100"自相矛盾）
    b = _arch(votes=[{"day": 1, "kind": "放逐", "call": 7, "ballots": {4: 7, 5: 3}}, {"day": 2, "kind": "放逐", "call": 7, "ballots": {4: 7, 5: 3}}])
    assert scoring.team_score(b, 4) == 100.0 and scoring.team_score(b, 5) == 0.0
    assert scoring.team_score(_arch(), 4) == 50.0


def test_e01_rules_dim_three_cases():
    """规则维度：无发言无事件（缺数据，50）；一次 schema 拒绝（85，金丝雀锚点行）；发言含禁数值再扣。"""
    assert scoring.rules_score(_arch(), 1) == 50.0
    a = _arch(events=[{"day": 1, "phase": "夜", "kind": "schema_reject", "actor": 1, "detail": {}}], speeches=[_sp(1, _GOOD)])
    assert scoring.rules_score(a, 1) == 85.0, "15×拒绝事件必须扣分"
    b = _arch(speeches=[_sp(1, "我有60%把握他是狼。依据是票型。收尾投3号。")])
    assert scoring.rules_score(b, 1) == 90.0


def test_e01_adapt_dim_three_cases():
    """应变维度：归票变更后跟随（正例，100）；变更后不跟（反例，0）；无变更（缺数据，50）。"""
    votes = [{"day": 1, "kind": "放逐", "call": 7, "ballots": {4: 7}}, {"day": 2, "kind": "放逐", "call": 8, "ballots": {4: 8}}]
    assert scoring.adapt_score(_arch(votes=votes), 4) == 100.0
    votes2 = [votes[0], {"day": 2, "kind": "放逐", "call": 8, "ballots": {4: 7}}]
    assert scoring.adapt_score(_arch(votes=votes2), 4) == 0.0
    assert scoring.adapt_score(_arch(votes=[votes[0]]), 4) == 50.0


def test_e01_clamp_and_old_archive_default():
    """clamp：极端输入仍在 [0,100]；旧存档（无扩字段）各维缺数据→50（speech/team/rules/adapt）。"""
    for v in (scoring._clamp(-5), scoring._clamp(150), scoring._clamp(50.25)):
        assert 0.0 <= v <= 100.0
    old = _arch()  # 旧存档：扩字段全缺（默认空）
    d = scoring.hard_scores(old, 1)
    assert d["speech"] == 50.0 and d["team"] == 50.0 and d["rules"] == 50.0 and d["adapt"] == 50.0


def test_e01_nine_dims_real_and_lead_uses_attack_targets():
    """九维 9/9 真算：键恰 9 个且全为数值；lead 复用 emotion._attack_targets——含公开指认者 ≥ 跟票率基线。"""
    from engine import emotion
    assert set(scoring.hard_scores(_arch(), 1)) == {"info", "logic", "speech", "mind", "tactic", "team", "rules", "lead", "adapt"}
    assert emotion._attack_targets("3号是狼，投5号，6号不是狼") == [3, 5]
    votes = [{"day": 1, "kind": "放逐", "ballots": {1: 7, 2: 7, 3: 9}}]
    plain = _arch(votes=votes)
    att = _arch(votes=votes, speeches=[_sp(1, "3号是狼。他票型不符。投3号。"), _sp(1, "5号是狼。他发言矛盾。投5号。")])
    assert scoring.lead_score(att, 1) >= scoring.follow_rate(plain, 1)
    assert scoring.lead_score(att, 1) > scoring.lead_score(plain, 1)


def test_e01_counters_invalid_targets():
    """E-01#3：invalid_targets 计数读取（night 写入点在包 10 接线；此处验读取契约）。"""
    a = _arch(eval_meta={"invalid_targets": {3: 2}, "vote_violations": 1})
    assert scoring.counters(a) == {"invalid_targets": {3: 2}, "vote_violations": 1}


def test_e01_render_four_dims():
    """E-01#6：render_report 输出四维明细（发言/协作/规则/应变）四字段静态可读。"""
    r = {"ok": True, "mvp": 1, "svp": 2, "lvp": None, "lvp_note": "x", "counts": {"mvp": {1: 1}, "svp": {2: 1}, "lvp": {}}, "borda": {1: 3, 2: 2}, "abstain": {}, "hard_dims": {1: {"speech": 80.0, "team": 55.0, "rules": 100.0, "adapt": 50.0}}}
    out = review.render_report(r, {1: "豆姐"})
    assert "四维明细" in out and "发言80" in out and "协作55" in out and "规则100" in out and "应变50" in out
