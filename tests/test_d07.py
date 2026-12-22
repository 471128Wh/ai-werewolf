# -*- coding: utf-8 -*-
"""D-07 警徽流五类变体：首夜双死／警上警下／被刀遗言／被毒遗言／被枪带走遗言——跳预言家 100% 给警徽流；目标连续对局不固定（画像驱动）；11 号可接警徽；无口信。
v21.0 snap-004 包 15：_FlowDecider.ai_decide 的 `... if False else ...` 冗余三元清理为直接 super 调用（静态等价）。
v22.0-snap-007（Z-52）：test_d07_human_can_receive_badge 改构造 human_seat=11（原无人类座位致 11 号按座位序落榜——断言不可达），且避开 11 号恰为预言家的种子。"""
import pytest
from util import make_game
from engine import badgeflow, database
from engine import ports
from fake_decider import FakeDecider


class _FlowDecider(FakeDecider):
    def __init__(self):
        super().__init__()
        self.flows = []

    def ai_decide(self, g, p, phase, extra_task="", temperature=None, max_tokens=None):
        if phase == "badge_flow":
            self.flows.append(extra_task)
            return {"content": "我是预言家，警徽流：先给8号，8号没了给3号。今天投5号。"}
        return super().ai_decide(g, p, phase, extra_task, temperature, max_tokens)


def _seer(g):
    return next(p for p in g.players if p.role == "预言家")


@pytest.mark.parametrize("scene", ["首夜双死", "警上警下", "被刀遗言", "被毒遗言", "被枪带走遗言"])
def test_d07_gives_flow_in_variants(scene):
    """（正例×5 变体）跳预言家时 100% 给警徽流：AI 生成文本含'警徽流'与顺序；目标附依据。"""
    g = make_game("classic", seed=1)
    seer = _seer(g)
    g["day"] = 1 if scene != "警上警下" else 2
    dec = _FlowDecider()
    ports.install_fake(dec)
    txt = badgeflow.badge_flow(g, None, seer, "查杀")
    assert "警徽流" in txt
    assert dec.flows and "交接顺序" in dec.flows[0] and "依据" in dec.flows[0]
    assert "口信" not in dec.flows[0]


def test_d07_targets_not_fixed_across_games():
    """（反例）目标不固定：画像变化后 logic 排序变化（目标随之变）；连续对局非同座（除非画像恰好同分）。"""
    g = make_game("classic", seed=1)
    before = badgeflow.targets(g, "查杀")
    db = {"profiles": {(g.personas.get(5) or {}).get("name"): {"games": 3, "wins": 2, "dims": {"logic": 95.0}}}, "games": [], "errors": [], "personas": {}, "openers": {}}
    after = badgeflow.targets(g, "查杀", db)
    assert after and after[0] == 5, "画像 logic 最高者应为首位"
    assert before, "无档案时目标仍稳定可追溯"


def test_d07_human_can_receive_badge():
    """（边界）11 号（人类）可接警徽：画像 logic 最高时入选目标顺序（人类档案键'你'）。"""
    g = None
    for seed in (1, 2, 3, 4):
        g = make_game("classic", seed=seed, human_seat=11)  # Z-52：构造人类座位
        if _seer(g).id != 11:  # 避开人类恰为预言家（预言家被排除）
            break
    assert _seer(g).id != 11, "四个种子里应存在人类非预言家的分布"
    db = {"profiles": {"你": {"games": 5, "wins": 4, "dims": {"logic": 99.0}}}, "games": [], "errors": [], "personas": {}, "openers": {}}
    order = badgeflow.targets(g, "查杀", db)
    assert 11 in order[:3]


def test_d07_no_oral_message():
    """（反例）警徽流无口信：生成文本与提示均不含'口信'字样。"""
    g = make_game("classic", seed=1)
    seer = _seer(g)
    dec = _FlowDecider()
    ports.install_fake(dec)
    badgeflow.badge_flow(g, None, seer, "金水")
    assert all("口信" not in t for t in dec.flows)
