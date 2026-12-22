# -*- coding: utf-8 -*-
"""EXP-1＋P1：发言全文进上下文＋预算降级（24/12000/600）。
v1.2：降级断言修正（B-04）——最远两条降级为 40 字摘要、第三条长发言保留。
v21.0 snap-004 返工 2（window_24）：候选窗口 [-24:]＝第 6–29 条——断言"第5条"改"第6条"（测试自身写错，不改代码）。"""
import config
from util import make_game
from agents import prompts
def _speech(g, pid, text, day=1):
    g["speeches"].append({"day": day, "pid": pid, "text": text, "tag": "发言"})
def test_digest_keeps_full_text():
    """600 字以内的发言全文进摘要。"""
    g = make_game()
    text = "我认为3号发言矛盾，票型不符，" * 15  # ≈225 字
    _speech(g, 2, text)
    d = prompts.speech_digest(g)
    assert text in d
def test_digest_window_24(monkeypatch):
    """候选窗口取最近 24 条（返工 2：[-24:]＝第 6–29 条；"第5条"已出窗——"第15/25 条"不含子串"第5条"，无假阳）。"""
    monkeypatch.setattr(config, "SPEECH_DIGEST_KEEP", 24)
    g = make_game()
    for i in range(30):
        _speech(g, (i % 10) + 1, f"第{i}条", day=1)
    d = prompts.speech_digest(g)
    assert "第29条" in d and "第6条" in d
    assert "第5条" not in d and "第4条" not in d
def test_digest_degrades_oldest_first(monkeypatch):
    """超预算最远先降级为 40 字摘要（monkeypatch(500)）：前两条降级、第三条长发言保留。"""
    monkeypatch.setattr(config, "SPEECH_CTX_CHARS", 500)
    g = make_game()
    long = "长" * 200
    for i in range(6):
        _speech(g, i + 1, long if i < 3 else "短" * 20, day=1)
    d = prompts.speech_digest(g)
    rows = d.split("\n")
    assert len(rows) == 6
    assert "长" * 200 not in rows[0] and "长" * 200 not in rows[1], "最远两条已降级"
    assert "长" * 200 in rows[2], "第三条长发言保留全文（降级后已入预算）"
    assert rows[0].startswith("1号: ") and rows[1].startswith("2号: ")
def test_quote_chars_cap(monkeypatch):
    """QUOTE_CHARS 统一执行（quote_player 与 render_speech_row 同上限）。"""
    monkeypatch.setattr(config, "QUOTE_CHARS", 50)
    g = make_game()
    text = "很长" * 100
    _speech(g, 2, text)
    assert len(prompts.render_speech_row(g["speeches"][-1]).split(": ", 1)[1]) == 50
    assert prompts.quote_player(text).count("很长") * 2 <= 100
