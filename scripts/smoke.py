# -*- coding: utf-8 -*-
"""无 Key 冒烟（第四关）：假决策器跑通 8 板多夜多昼，验证主结算链不炸。
基线四要素（v18.5 R4）：install_fake 注入 / os.environ.pop 双保险 / assert 语义断言 / witch 键保留。
v20.1 适配：detonations_total 与 election_state 局级键（A-01）——fake 不自爆，
竞选经 T0 强制上警走唯一当选；idiot_speech/vote_reason 显式相位（防默认回座位号走偏）。
v21.0 P-04（B-25 防假绿）：加"至少一次走到放逐投票"断言——B-16 修后 fake"不自爆"经 is_negated(raw, "自爆") 判否定不再引爆，Day1 发言轮完整、可达 _vote_round。
v21.0 snap-004（S-01）：防烂局分支条件 `g["day"] < 6` 在主循环 6 次后恒假（死码）→ 改为 `< config.MAX_GAME_DAYS`（可达）。
用法：python scripts/smoke.py"""
import os
import pathlib
import sys
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.pop("AI_WW_API_KEY", "")  # 双保险：环境残留 key 也不走真实路径
os.environ.pop("AI_WW_MODEL", "")
import config  # noqa: E402
from engine import ports, state, night, day  # noqa: E402


def fake_decide(g, p, phase, extra_task="", temperature=None, max_tokens=None):
    """确定性假决策：未知 phase 回座位号 1（保证夜链被走到）。"""
    if phase == "vote":
        alive = [q.id for q in state.alive(g) if q.id != p.id]
        return {"content": f"{alive[0]}号|他发言矛盾"} if alive else {"content": "弃票"}
    if phase == "vote_reason":
        return {"content": "查杀有矛盾"}  # 护栏直过
    if phase == "gun":
        return {"content": "压枪"}
    if phase == "badge":
        return {"content": "撕徽"}
    if phase == "witch":
        return {"content": "不用"}  # witch 键显式覆盖
    if phase == "duel":
        return {"content": "不决斗"}
    if phase == "detonate":
        return {"content": "不自爆"}  # B-16 修后：经 is_negated(raw, "自爆") 判否定 → 不爆
    if phase == "last_words":
        return {"content": "我是好人"}
    if phase == "idiot_speech":
        return {"content": "我是白痴。"}
    return {"content": "1"}  # election/withdraw/guard/seer/learn 等回座位号


def fake_speech(g, p, *a, **k):
    return {"text": "我先听听大家的发言，暂时不站边。", "emotion": None, "read": None}


def fake_tag(g, pid, pe):
    return None


def fake_store(g, p, er):
    return False


def fake_channel(g, actors):
    g["wolf_plan"] = {"day": g["day"], "knife": None, "roles": []}


class FakeDecider:
    ai_decide = staticmethod(fake_decide)
    ai_speech = staticmethod(fake_speech)
    tag_speech_emotion = staticmethod(fake_tag)
    store_emotion_read = staticmethod(fake_store)
    wolf_channel_round = staticmethod(fake_channel)


def run_boards():
    ok = 0
    for bid in config.BOARDS:
        g = state.new_game(board_id=bid, human_seat=None, rotation_seed=7)
        for _ in range(6):
            night.run_night(g, None)
            if state.check_win(g):
                break
            day.run_day(g, None)
            if state.check_win(g):
                break
        if g.winner is None and g["day"] < config.MAX_GAME_DAYS:  # S-01：原 < 6 恒假（主循环后 day=6）
            for _ in range(3):  # 防烂局：最多再推 3 昼夜
                night.run_night(g, None)
                if state.check_win(g):
                    break
                day.run_day(g, None)
                if state.check_win(g):
                    break
        assert g.winner is None or g.winner in ("好人", "狼人"), f"板{bid}非法胜负"
        assert g["day"] <= config.MAX_GAME_DAYS, f"板{bid}天数越界"
        assert g["election_state"] in ("pending", "interrupted", "cancelled", "done"), f"板{bid}竞选状态机非法值: {g['election_state']}"
        voted = sum(1 for v in g.votes if v.get("kind") in ("放逐", "放逐PK"))  # P-04（B-25 防假绿）
        assert voted >= 1, f"板{bid}全程未走到放逐投票（P-04/B-25 防假绿）"
        if bid == "gargoyle":  # 守墓人板：验尸链路被走到
            assert any(e.get("kind") == "守墓" for e in g["night_log"]), "gargoyle 板夜链未走到守墓人验尸"
        ok += 1
    return ok


def main():
    ports.install_fake(FakeDecider())
    n = run_boards()
    assert n == len(config.BOARDS), "8 板未全部跑通"
    print(f"✓ 无 Key 冒烟通过：{n} 板多夜多昼结算链无崩溃（含守墓人验尸链；竞选状态机值合法；至少一次走到放逐投票）")
    ports.reset()


if __name__ == "__main__":
    main()
