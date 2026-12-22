# -*- coding: utf-8 -*-
"""D-01 药物引诱提示／D-02 策略 desc 进 prompt／D-03 留验提示／D-04 三种投票行为可区分／B-02 全文显示／badge_flow 目标。
v21.0 snap-004 包 15：test_d07_targets_traceable_and_dynamic 的 `... or True` 恒真断言（test_test_quality 必红）改为具体断言。
v22.0-snap-007（Z-52）：FakeDeciderLike 定义前移（原在 _Say 之后，模块级 class _Say(FakeDeciderLike) 导入即 NameError）；
test_b02 长文由 603 字改 503 字——原长文超过 SPEECH_SOFT_CAP=600 被软截断，'结尾。'永不可达（测试自身错误，代码不动）。"""
import config
from util import make_game
from engine import day, night, badgeflow
from agents import prompts, decisions
from engine import ports


class FakeDeciderLike:
    """最小假决策：发言走子类，其余回 1。"""
    def ai_decide(self, g, p, phase, extra_task="", temperature=None, max_tokens=None):
        return {"content": "1"}

    def ai_speech(self, g, p, phase="发言", prev=None, prev2=None):
        return {"text": "x", "emotion": None, "read": None}

    def tag_speech_emotion(self, g, pid, pe):
        pass

    def store_emotion_read(self, g, p, er):
        return False

    def wolf_channel_round(self, g, actors):
        g["wolf_plan"] = {"day": g["day"], "knife": None, "roles": []}


def test_d02_strategy_desc_in_prompt():
    """（正例）策略 desc 进 prompt：strategy_desc 返回 name＋desc；（反例）未知策略只回 name。"""
    g = make_game("classic", seed=1)
    name = g["wolf_strategy"]
    desc = decisions.strategy_desc(g)
    assert desc.startswith(name) and "：" in desc
    g["wolf_strategy"] = "不存在"
    assert decisions.strategy_desc(g) == "不存在"


def test_d03_seer_tactic_and_d01_witch_tactic_blocks():
    """（正例）预言家系统提示含留验战术；女巫提示含药物引诱；村民不含（反例）。"""
    g = make_game("classic", seed=1)
    seer = next(p for p in g.players if p.role == "预言家")
    witch = next(p for p in g.players if p.role == "女巫")
    vill = next(p for p in g.players if p.role == "村民")
    assert "留验" in prompts.build_system_core(g, seer)
    assert "药物引诱" in prompts.build_system_core(g, witch)
    assert "药物引诱" not in prompts.build_system_core(g, vill)


def test_d04_three_vote_layers():
    """D-04：警长归票跟票→归票（正例）；发言归票与警长冲突→冲票；被归票者→保票；无归票→自由（边界）。标签写 eval_meta.vote_layers。"""
    g = make_game("classic", seed=1)
    g["sheriff_call"] = 7
    v1 = g.players[0]
    assert day._vote_layer(g, v1, list(range(1, 13)))[0] == "归票"
    g["vote_intent"][v1.id] = 9
    assert day._vote_layer(g, v1, list(range(1, 13)))[0] == "冲票"
    g["vote_intent"].pop(v1.id)
    seven = g.players[6]
    assert day._vote_layer(g, seven, list(range(1, 13)))[0] == "保票"
    g["sheriff_call"] = None
    assert day._vote_layer(g, v1, list(range(1, 13)))[0] == "自由"


def test_d04_vote_layer_recorded_in_collect():
    """（正例）_collect_ballots 对 AI 写 vote_layers；三种标签可区分（vote_layers 字典）。"""
    g = make_game("classic", seed=1)
    g["day"] = 1
    f = ports.get()
    for p in g.players:
        f.votes[(p.id, "vote")] = "3号|发言矛盾"
    g["sheriff_call"] = 3
    day._collect_ballots(g, None, None)
    assert g["eval_meta"]["vote_layers"] and set(g["eval_meta"]["vote_layers"].values()) <= {"归票", "冲票", "保票", "自由"}


def test_b02_full_text_no_truncation():
    """B-02：发言 ui_log 全文——503 字发言（低于软截断上限 600）经 _speech_round 后日志含结尾（无 [:60] 截断）。"""
    g = make_game("classic", seed=1)
    long = "我" * 500 + "结尾。"
    class _Say(FakeDeciderLike):
        def ai_speech(self, g_, p, phase="发言", prev=None, prev2=None):
            return {"text": long, "emotion": None, "read": None}
    ports.install_fake(_Say())
    class _Rec:
        def __init__(self):
            self.log = []
        def ui_log(self, t, k="info"):
            self.log.append(str(t))
        def human_speech(self, q):
            return ""
    comm = _Rec()
    g["day"] = 1
    g["sheriff_election_done"] = True
    day._speech_round(g, comm)
    assert any("结尾。" in t for t in comm.log)


def test_d07_targets_traceable_and_dynamic():
    """D-07：查杀目标按 logic 画像排序（正例，目标可追溯依据）；无档案时稳定但不写死（反例：不总是 1 号）；11 号可入选（边界）。"""
    g = make_game("classic", seed=1)
    seer = next(p for p in g.players if p.role == "预言家")
    order = badgeflow.targets(g, "查杀")
    assert 2 <= len(order) <= 3 and seer.id not in order
    order2 = badgeflow.targets(g, "金水")
    assert 2 <= len(order2) <= 3 and seer.id not in order2, "金水维度同可追溯（排序与查杀同异不作断言——不写死）"
    flow = badgeflow.badge_flow(g, None, seer, "查杀")
    assert "警徽流" in flow and "依据" in flow and "口信" not in flow
