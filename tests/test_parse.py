# -*- coding: utf-8 -*-
"""C-01：座位号解析统一出口——接受 'X号'/'X'/'归票X号'/'同意，刀X号'；cands 校验；0 语义；无数字 → None。
v21.0 收口批 1d-11（1d-07）：P-02 第九家族否定拒绝／B-68 句中否定／is_negated 前缀判定保留与动词不在文本边界／negates 小句边界。
v21.0 snap-004：＋B-3 动词优先（'我觉得3号可疑，归票5号'→5）；＋B-87 签名注解核。"""
import inspect
from engine.parse import parse_seat, is_negated, negates
def test_forms():
    assert parse_seat("5号") == 5
    assert parse_seat("归票5号") == 5
    assert parse_seat("5") == 5
    assert parse_seat("同意，刀7号") == 7
    assert parse_seat("移交12号") == 12
def test_zero_semantics():
    assert parse_seat("0") is None
    assert parse_seat("0", allow_zero=True) == 0
    assert parse_seat("空守 0") is None
def test_cands_validation():
    assert parse_seat("13", cands=[1, 2, 3]) is None
    assert parse_seat("2", cands=[1, 2, 3]) == 2
    assert parse_seat("99号", cands=list(range(1, 13))) is None
def test_no_digits():
    assert parse_seat("压枪") is None
    assert parse_seat("不用") is None
    assert parse_seat("") is None
    assert parse_seat(None) is None
# ── v21.0 收口批 1d-11（P-02 第九家族／B-68 句中否定／B-71 注解）──
def test_p02_negation_family():
    """第九家族（正例）：不学5号/不守5号/不刀5号/不归票5号/不带5号 → None；（反例）'学5号'→5。"""
    for raw in ("不学5号", "不守5号", "不刀5号", "不归票5号", "不带5号"):
        assert parse_seat(raw) is None, raw
    assert parse_seat("学5号") == 5
    assert parse_seat("守 5号") == 5
def test_b68_mid_sentence_negation():
    """B-68：句中否定——'我拒绝学5号'不计目标；'我拒绝自爆'整体否定；'我拒绝移交X号'否定；
    '我不同意刀5号'不计提案；（反例）'我决斗5号'不否定；（边界）cands 不改变否定拒绝。"""
    assert parse_seat("我拒绝学5号") is None
    assert is_negated("我拒绝自爆", "自爆") is True
    assert is_negated("我拒绝移交8号", "移交") is True and negates("我拒绝移交8号", "移交") is True
    assert is_negated("我不同意刀5号", "刀") is True
    assert is_negated("我决斗5号", "决斗") is False
    assert parse_seat("我拒绝学5号", cands=[1, 2, 3, 5]) is None
def test_b68_clause_scope():
    """B-68：小句边界——'自爆不带走5号'否定带走（正例）；'自爆带走5号'不否定（反例）；
    句读符后另起小句不继承否定；'不是，我自爆'按任务书'句首到动词整段'口径判否定（声明口径）。"""
    assert negates("自爆不带走5号", "带") is True
    assert negates("自爆带走5号", "带") is False
    assert is_negated("我觉得他可疑，自爆", "自爆") is False
    assert negates("我觉得他可疑，自爆带走5号", "带") is False
    assert is_negated("不是，我自爆", "自爆") is True
def test_is_negated_prefix_kept():
    """无动词沿用前缀判定：'不自爆' True；'' False；'自爆' False；（边界）动词不在文本中 False。"""
    assert is_negated("不自爆") is True
    assert is_negated("") is False
    assert is_negated("自爆") is False
    assert is_negated("自爆", "决斗") is False
# ── v21.0 snap-004（返工层顺手修 B-3／返工 5 B-87）──
def test_b3_verb_takes_its_target():
    """B-3（snap-004 顺手修）：动词在场优先取动词后目标——'我觉得3号可疑，归票5号'→5；'第3天刀5号'→5；
    （反例）无动词取首个数字'5号'→5；（边界）否定仍先于动词拒绝'不刀5号'→None。"""
    assert parse_seat("我觉得3号可疑，归票5号") == 5
    assert parse_seat("第3天刀5号") == 5
    assert parse_seat("5号") == 5
    assert parse_seat("不刀5号") is None
def test_b87_annotations_present():
    """B-87（snap-004 返工 5）：is_negated/negates/parse_seat 签名带参数与返回注解（原 docstring 声称失实已删）。"""
    from engine import parse
    for fn in (parse.is_negated, parse.negates, parse.parse_seat):
        sig = inspect.signature(fn)
        assert all(p.annotation is not inspect.Parameter.empty for p in sig.parameters.values()), fn.__name__
        assert sig.return_annotation is not inspect.Signature.empty, fn.__name__
