# -*- coding: utf-8 -*-
"""C-01 夜聊多轮：≥3 轮对话循环；刀口决策依据可追溯夜聊＋E-02 画像；人类知情狼全文可见；G-03 knife 快照；invalid_targets 计数；夜聊结构违规只记事件；否定式不计提案。
v21.0 snap-004 包 16：test_c01_invalid_targets_counted 断言随 night._seer_action 恢复 C-03 重问同步为计 2（与 docstring 一致）。"""
from util import make_game, RecComm
from engine import night, glog, database, ports
from fake_decider import FakeDecider


class _TalkDecider(FakeDecider):
    """夜聊假决策：每轮回'刀X号|画像理由'；记调用次数。"""
    def __init__(self, target):
        super().__init__()
        self.target = target
        self.calls = []

    def ai_decide(self, g, p, phase, extra_task="", temperature=None, max_tokens=None):
        if phase == "wolf_chat":
            self.calls.append(p.id)
            return {"content": f"刀{self.target}号|画像显示他验狼准"}
        if phase == "knife":
            return {"content": str(self.target)}
        return super().ai_decide(g, p, phase, extra_task, temperature, max_tokens)


def _wolves(g):
    return [p for p in g.players if p.role in ("狼人", "白狼王", "狼王", "梦魇") and p.alive]


def test_c01_night_talk_three_rounds():
    """（正例）夜聊 ≥3 轮：每只 AI 狼每轮一次发言，wolf_channel 记录带 round；刀口落地。"""
    g = make_game("classic", seed=1)
    wolves = _wolves(g)
    tgt = next(q.id for q in g.players if q.role == "村民")
    dec = _TalkDecider(tgt)
    ports.install_fake(dec)
    g["day"] = 1
    proposal = night._wolf_round(g, None)
    rounds = {e.get("round") for e in g["wolf_channel"] if e.get("pid") in [w.id for w in wolves]}
    assert rounds >= {1, 2, 3}, "夜聊至少 3 轮"
    assert proposal == tgt and g["_wolf_knife_prefs"] == [tgt]


def test_c01_knife_basis_in_prompt_and_snapshot():
    """（正例）刀口依据：夜聊提示含画像行（E-02）；G-03 knife 快照 basis 含'夜聊协商'＋画像；raw 含夜聊原文。"""
    g = make_game("classic", seed=1)
    tgt = next(q.id for q in g.players if q.role == "村民")
    seen = {}
    class _Probe(_TalkDecider):
        def ai_decide(self, g_, p, phase, extra_task="", temperature=None, max_tokens=None):
            if phase == "wolf_chat":
                seen.setdefault("prompt", extra_task)
            return super().ai_decide(g_, p, phase, extra_task, temperature, max_tokens)
    ports.install_fake(_Probe(tgt))
    g["day"] = 1
    night._wolf_round(g, None)
    assert "数据库画像·刀口依据" in seen["prompt"] and "禁止随机刀" in seen["prompt"]
    snaps = glog.query(g, kind="knife")
    assert snaps and "夜聊协商" in snaps[0]["basis"] and "刀" in snaps[0]["raw"]


def test_c01_human_informed_wolf_sees_full_talk():
    """（正例·R-21-7）人类知情狼可见夜聊全文（无 50 字截断）；黑板含轮次。"""
    g0 = make_game("classic", seed=1)
    wolf_id = next(p.id for p in g0.players if p.role in ("狼人", "白狼王", "狼王", "梦魇"))
    g = make_game("classic", seed=1, human_seat=wolf_id)
    tgt = next(q.id for q in g.players if q.role == "村民")
    ports.install_fake(_TalkDecider(tgt))
    comm = RecComm()
    g["day"] = 1
    night._wolf_round(g, comm)
    boards = [t for t in comm.log if "狼队黑板" in t]
    assert boards and "(第1轮)" in boards[0] and "刀" in boards[0]


def test_c01_negated_stance_not_counted():
    """（反例）'不刀X号'/'我不同意刀X号'不计提案（夜聊口径与 P-02 一致）；协商无果走独立兜底。"""
    g = make_game("classic", seed=1)
    tgt = next(q.id for q in g.players if q.role == "村民")
    class _Neg(_TalkDecider):
        def ai_decide(self, g_, p, phase, extra_task="", temperature=None, max_tokens=None):
            if phase == "wolf_chat":
                return {"content": f"我不同意刀{self.target}号|理由"}
            return super().ai_decide(g_, p, phase, extra_task, temperature, max_tokens)
    ports.install_fake(_Neg(tgt))
    g["day"] = 1
    proposal = night._wolf_round(g, None)
    assert proposal == tgt, "协商无果→独立兜底（knife 相位回 target）"
    assert not any(e.get("text", "").startswith("（反对刀") for e in g["wolf_channel"])


def test_c01_invalid_targets_counted():
    """（边界）目标解析失败计 invalid_targets（E-01#3）；强制相位重问一次后仍失败 → 计 2（C-03 恢复后）。"""
    g = make_game("classic", seed=1)
    seer = next(p for p in g.players if p.role == "预言家")
    f = ports.get()
    f.raw["seer"] = "99号"
    g["day"] = 1
    night._seer_action(g, None)
    assert g["eval_meta"]["invalid_targets"][seer.id] == 2 and not any(e["kind"] == "验" for e in g["night_log"])
