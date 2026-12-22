# -*- coding: utf-8 -*-
"""复盘系统测试：聚合 / 重复票拒绝 / Borda 计分（E-01）/ 中位数 / 自投票 / 法定票数 / LVP≥2票 + lvp_note / LVP 空缺分母 / 通道注入（C-06）。不依赖 LLM。
v21.0 收口批 1d-11：追加 P-05 适配器契约三例（1d-01）＋A-02 涟漪两例（1d-02）＋C-06 注入例。
v21.0 snap-004 返工 3：test_self_vote_allowed 补齐 dims（缺维→"维度分缺失"，原断言 is None 必假——测试自身写错，不改代码）；
B-92 记账：基线 12 例＋追加 6 例；X-06：适配器 meta 透传核。"""
import json
from engine import aggregate, review, scoring, meta
from agents import reviewer
def _archive(n=12):
    players = [{"pid": i, "persona": f"P{i}", "role": "平民", "human": False} for i in range(1, n + 1)]
    return scoring.GameArchive(winner="好人", players=players, deaths=[], votes=[], speeches=[], reads={}, night_log=[])
def _dims(voter, pids):
    return {p: {d: 60 for d in aggregate.DIMS} for p in pids if p != voter}
def test_self_vote_allowed():
    b = {"mvp": 1, "svp": 2, "lvp": 3, "dims": _dims(1, [1, 2, 3])}  # 返工 3：补齐维度
    assert aggregate.validate_ballot(b, 1, [2, 3]) is None
def test_duplicate_rejected():
    b = {"mvp": 2, "svp": 2, "lvp": 3, "dims": {}}
    assert aggregate.validate_ballot(b, 1, [1, 2, 3]) == "MVP/SVP/LVP 重复"
def test_nonexistent_rejected():
    b = {"mvp": 1, "svp": 2, "lvp": 99, "dims": {}}
    assert aggregate.validate_ballot(b, 1, [1, 2, 3]) == "票选对象不在名单"
def test_lvp_needs_two_votes_with_note():
    """LVP 需 ≥2 票（防一票定罪）；空缺时 lvp_note 给出谁差一票。"""
    bs = [{"voter": 1, "mvp": 2, "svp": 3, "lvp": 4, "dims": {}}, {"voter": 2, "mvp": 2, "svp": 4, "lvp": 5, "dims": {}}]
    r = aggregate.finalize(bs, {i: 50.0 for i in range(1, 7)}, (0.6, 0.4))
    assert r["lvp"] is None
    assert "仅" in (r["lvp_note"] or ""), "空缺原因必须可读"
def test_lvp_two_votes_awarded():
    bs = [{"voter": 1, "mvp": 2, "svp": 3, "lvp": 6, "dims": {}}, {"voter": 2, "mvp": 2, "svp": 4, "lvp": 6, "dims": {}}]
    r = aggregate.finalize(bs, {i: 50.0 for i in range(1, 8)}, (0.6, 0.4))
    assert r["lvp"] == 6 and r["lvp_note"] is None
def test_borda_scores():
    """E-01：Borda 计分正确——MVP +3 / SVP +2 / LVP −2。"""
    bs = [{"voter": 1, "mvp": 2, "svp": 3, "lvp": 4, "dims": {}}, {"voter": 2, "mvp": 2, "svp": 4, "lvp": 5, "dims": {}}]
    r = aggregate.finalize(bs, {i: 50.0 for i in range(1, 7)}, (0.6, 0.4))
    assert r["borda"][2] == 6  # 2×MVP
    assert r["borda"][3] == 2  # 1×SVP
    assert r["borda"][4] == 0  # +2 −2
    assert r["borda"][5] == -2  # 1×LVP
def test_median_not_mean():
    """10 票 50 分 + 1 票 100 分：中位数=50（均值 54.5）→ 锁死 median。"""
    bs = [{"voter": i, "mvp": 99, "svp": 98, "lvp": 97, "dims": {1: {"logic": 100 if i == 0 else 50}}} for i in range(11)]
    assert aggregate.median_dims(bs)[1]["logic"] == 50
def test_review_flow_and_self_votes(monkeypatch, tmp_path):
    monkeypatch.setattr(meta, "DATA", tmp_path / "meta.json")
    a = _archive()
    pids = [p["pid"] for p in a.players]
    q = [{"mvp": v, "svp": (v % 12) + 1, "lvp": (v + 5) % 12 + 1, "dims": _dims(v, pids)} for v in pids]
    def fake_ask(kind, messages):
        return json.dumps(q.pop(0))
    r = review._review_archive(a, fake_ask, dict(review.REVIEW_DEFAULT), ballot=reviewer.ask_ballot)
    assert r["ok"] is True
    assert r["self_votes"]["mvp"] == 12, "自投 MVP 必须被统计"
def test_voter_accuracy_lvp_none(monkeypatch, tmp_path):
    """LVP 空缺时准确率分母按非空奖项（命中 mvp+svp = 1.0 而非 0.67）。"""
    monkeypatch.setattr(meta, "DATA", tmp_path / "meta.json")
    a = _archive()
    pids = [p["pid"] for p in a.players]
    lvps = [1, 4, 5, 6, 7, 8, 9, 10]  # 8 张票 LVP 各不相同 → 空缺
    qs = [{"mvp": 2, "svp": 3, "lvp": lvps[i], "dims": _dims(pids[i], pids)} for i in range(8)]
    def fake_ask(kind, messages):
        return json.dumps(qs.pop(0)) if qs else "垃圾"
    r = review._review_archive(a, fake_ask, dict(review.REVIEW_DEFAULT), ballot=reviewer.ask_ballot)
    assert r["ok"] is True and r["lvp"] is None
    assert all(v == 1.0 for v in r["voter_accuracy"].values()), \
        "LVP 空缺不得扣分"
def test_quorum(monkeypatch, tmp_path):
    monkeypatch.setattr(meta, "DATA", tmp_path / "meta.json")
    a = _archive()
    pids = [p["pid"] for p in a.players]
    n = {"c": 0}
    def fake_ask(kind, messages):
        n["c"] += 1
        if n["c"] > 7:
            return "垃圾"
        v = pids[n["c"] - 1]
        return json.dumps({"mvp": (v % 12) + 1, "svp": (v + 5) % 12 + 1, "lvp": (v + 9) % 12 + 1, "dims": _dims(v, pids)})
    r = review._review_archive(a, fake_ask, dict(review.REVIEW_DEFAULT), ballot=reviewer.ask_ballot)
    assert r["ok"] is False and "有效票" in r["reason"], "7 票 < 法定 8 必须复盘失败"
def test_ask_ballot_parse_error():
    b, err = reviewer.ask_ballot(lambda k, m: "不是JSON", 1, {}, [2, 3], [1, 2, 3])
    assert b is None and err
def test_no_review_channel_returns_not_ok():
    """C-06：评审通道未注入且未传 ballot → 显式返回未注入，不崩也不静默。"""
    a = _archive()
    r = review._review_archive(a, lambda k, m: "x", dict(review.REVIEW_DEFAULT), ballot=None)
    assert r["ok"] is False and "未注入" in r["reason"]
def test_c06_injected_channel_used(monkeypatch, tmp_path):
    """C-06：经 ports.install_review 注入后 review_game 不传参亦可复盘（engine 零反向 import）。"""
    from engine import ports
    monkeypatch.setattr(meta, "DATA", tmp_path / "meta.json")
    a = _archive()
    pids = [p["pid"] for p in a.players]
    q = [{"mvp": v, "svp": (v % 12) + 1, "lvp": (v + 5) % 12 + 1, "dims": _dims(v, pids)} for v in pids]
    def fake_ask(kind, messages):
        return json.dumps(q.pop(0))
    ports.install_review(fake_ask, reviewer.ask_ballot)
    r = review.review_game(a)
    assert r["ok"] is True and r["self_votes"]["mvp"] == 12
# ── v21.0 收口批 1d-11（1d-01·P-05 契约／1d-02·A-02 涟漪）──
def test_p05_adapter_contract(monkeypatch):
    """P-05（X-21-1）：postgame 适配器 ask(kind, messages) 两参——kind 被丢弃、messages 为 list 透传给 ask_messages。"""
    from engine import ports
    import scripts.postgame as pg
    from agents import llm
    calls = []
    monkeypatch.setattr(llm, "ask_messages", lambda messages, **k: calls.append(messages) or "ok")
    pg._install_review()
    ask, ballot = ports.review_channels()
    msgs = [{"role": "user", "content": "x"}]
    assert ask("ballot", msgs) == "ok"
    assert calls == [msgs] and isinstance(calls[0], list)
    assert ballot is reviewer.ask_ballot
def test_p05_render_report_ok_false_shows_reason():
    """P-05（X-21-2）：ok:False 结果先打 reason（含弃权表），不走进奖项字段。"""
    r = {"ok": False, "reason": "有效票 0 < 法定 8", "abstain": {1: "解析失败: x"}}
    txt = review.render_report(r, {})
    assert "复盘失败" in txt and "有效票 0 < 法定 8" in txt and "解析失败" in txt
    assert "MVP" not in txt
def test_p05_twelve_ballots_not_all_abstain(monkeypatch, tmp_path):
    """P-05 静态推演落测试：经两参适配器＋合法应答，12 票进入解析——abstain 为空、ok True。"""
    from engine import ports
    import scripts.postgame as pg
    from agents import llm
    monkeypatch.setattr(meta, "DATA", tmp_path / "meta.json")
    a = _archive()
    pids = [p["pid"] for p in a.players]
    def fake_ask(messages, **k):
        payload = json.loads(messages[1]["content"])
        v = payload["you_are"]
        return json.dumps({"mvp": (v % 12) + 1, "svp": (v + 5) % 12 + 1, "lvp": (v + 9) % 12 + 1, "dims": _dims(v, pids)})
    monkeypatch.setattr(llm, "ask_messages", fake_ask)
    pg._install_review()
    r = review.review_game(a)
    assert r["ok"] is True and r["abstain"] == {}
def test_a02_archive_view_json_dumps():
    """A-02 涟漪（1d-02）：archive_view 对 Death/Vote 实例 dict 化——json.dumps 可用。"""
    from engine.records import Death, Vote
    a = _archive()
    a.deaths.append(Death(day=1, pid=3, cause="夜刀", role="村民"))
    a.votes.append(Vote(day=1, kind="放逐", ballots={1: 2}, tally="2号"))
    assert json.dumps(scoring.archive_view(a), ensure_ascii=False)  # 不抛且非空即通过
def test_a02_ask_ballot_dump_error_abstains():
    """A-02 涟漪（1d-02）：档案不可序列化时 ask_ballot 按解析失败弃权，不抛。"""
    from engine.records import Death
    class Bad:
        pass
    a = _archive()
    a.deaths.append(Death(day=1, pid=3, cause="夜刀", role="村民", badge=Bad()))
    b, err = reviewer.ask_ballot(lambda k, m: "x", 1, scoring.archive_view(a), [2], [1, 2])
    assert b is None and "解析失败" in err
# ── v21.0 snap-004（X-06 适配器 meta 透传）──
def test_x06_adapter_passes_meta(monkeypatch):
    """X-06（snap-004）：适配器把模块级 meta dict 传入 ask_messages——token 计量与回退标记不再失效。"""
    from engine import ports
    import scripts.postgame as pg
    from agents import llm
    seen = {}
    monkeypatch.setattr(llm, "ask_messages", lambda messages, meta=None, **k: seen.setdefault("meta", meta) or "ok")
    pg._install_review()
    ask, _ = ports.review_channels()
    ask("ballot", [{"role": "user", "content": "x"}])
    assert isinstance(seen["meta"], dict) and seen["meta"] is pg._REVIEW_META
