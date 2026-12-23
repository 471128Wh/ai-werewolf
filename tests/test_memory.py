# -*- coding: utf-8 -*-
"""发言记忆：预告检测与剥除；事实核查；摘要表。
v1.2：＋V-01 notebook 不崩且渲染怀疑（g.beliefs 修复）；＋F-03 守墓条目特殊渲染。
v21.0 收口批 1d-11（1d-06·B-67）：票型核查先按 kind 过滤到放逐类并对 ballots or 空——上警 Vote 不崩。"""
from util import make_game
from engine import memory
def test_preamble_detected():
    assert memory.meta_preamble("我先回应一下这个发言")
    assert memory.meta_preamble("待会儿我再总结票型")
def test_substance_not_preamble():
    assert not memory.meta_preamble("我觉得3号的发言有矛盾")
def test_strip_meta():
    assert memory.strip_meta("我先回应一下，我觉得3号有问题").startswith("我觉得")
def test_validate_fake_claim():
    """编造查验（无人报过）必须被抓。"""
    g = make_game()
    p = g.players[0]
    errs = memory.validate_speech_facts(g, p, "5号报验说8号是查杀")
    assert any("5号" in e for e in errs)
def test_validate_fake_vote():
    """编造票型（记录里没有）必须被抓。"""
    g = make_game()
    p = g.players[0]
    g.votes.append({"day": 1, "kind": "放逐", "ballots": {1: 2}, "tally": "2号"})
    errs = memory.validate_speech_facts(g, p, "3号投了5号")
    assert any("3号投5号" in e for e in errs)
def test_validate_true_claim_passes():
    g = make_game()
    p = g.players[0]
    g["speeches"].append({"day": 1, "pid": 5, "text": "我是预言家，验了8号", "tag": "发言"})
    errs = memory.validate_speech_facts(g, p, "5号报验了8号")
    assert not any("5号" in e for e in errs)
def test_summary_table():
    g = make_game()
    g["speeches"].append({"day": 1, "pid": 5, "text": "我是女巫，验了8号", "tag": "发言"})
    g.votes.append({"day": 1, "kind": "放逐", "ballots": {5: 8}, "tally": "8号"})
    t = memory.speech_summary_table(g)
    assert "5号" in t and "女巫" in t and "8号" in t
def test_v01_notebook_renders_beliefs_without_crash():
    """V-01：notebook_text 必须读 g.beliefs（Game 字段）——原 g["beliefs"] 必 KeyError。"""
    g = make_game()
    p = g.players[0]
    g.beliefs[p.id][2] = 6
    g.belief_reasons[p.id][2] = "测试先验"
    txt = memory.notebook_text(g, p)  # 不崩即修复成立
    assert "2号6/10" in txt and "测试先验" in txt
def test_f03_gravekeeper_entry_rendered_readably():
    """F-03：守墓条目特殊渲染——无目标不出"守墓号"病句。"""
    g = make_game("gargoyle")
    gk = next(p for p in g.players if p.role == "守墓人")
    g["night_log"].append({"night": 1, "kind": "守墓", "target": None, "actor": gk.id, "result": "无信息"})
    txt = memory.notebook_text(g, gk)
    assert "第1夜守墓：无信息" in txt
    assert "守墓号" not in txt and "None" not in txt
# ── v21.0 收口批 1d-11（1d-06·B-67）──
def test_b67_ballots_none_no_crash():
    """B-67（正例）：先追加上警记录（Vote ballots=None）再核查'3号投了5号'——不崩且报错。"""
    from engine.records import Vote
    g = make_game()
    p = g.players[0]
    g.votes.append(Vote(day=1, kind="上警", runners=[1, 2]))
    errs = memory.validate_speech_facts(g, p, "3号投了5号")
    assert any("3号投5号" in e for e in errs)
def test_b67_only_runup_not_compared():
    """B-67（反例）：仅有警长类记录（非放逐）时不作票型比对——报'票型记录里没有'而非崩溃。"""
    from engine.records import Vote
    g = make_game()
    p = g.players[0]
    g.votes.append(Vote(day=1, kind="警长", ballots={4: 2}, tally="2号"))
    errs = memory.validate_speech_facts(g, p, "4号投了2号")
    assert any("4号投2号" in e for e in errs)
def test_b67_true_exile_vote_passes():
    """B-67（边界）：真实放逐票（Vote 实例与放逐PK dict）通过核查。"""
    from engine.records import Vote
    g = make_game()
    p = g.players[0]
    g.votes.append(Vote(day=1, kind="放逐", ballots={3: 5}, tally="5号"))
    assert not any("3号投5号" in e for e in memory.validate_speech_facts(g, p, "3号投了5号"))
    g.votes.append({"day": 2, "kind": "放逐PK", "ballots": {6: 7}, "tally": "7号"})
    assert not any("6号投7号" in e for e in memory.validate_speech_facts(g, p, "6号投了7号"))


# ── v22.1 大改批5：金丝雀补杀 ──
def test_claim_index_only_claimants():
    """声明索引只含有声明的座位——事实核查只查"说过什么"的人。金丝雀补杀：事实核查失效。"""
    from engine import memory
    from util import make_game
    g = make_game()
    g["speeches"] = [{"day": 1, "pid": 1, "text": "我是预言家，昨晚验了8号。", "tag": "发言"}, {"day": 1, "pid": 2, "text": "今天天气不错。", "tag": "发言"}]
    idx = memory._claim_index(g)
    assert set(idx) == {1}, idx
    assert idx[1]["role"] or idx[1]["checks"], "有声明却被漏记"
