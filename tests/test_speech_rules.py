# -*- coding: utf-8 -*-
"""D-05：三段式骨架（正/反/边界）／四类禁忌／重写提示／法官台词与节奏角色。
v22.0-snap-007：＋C22-09 黑话守卫（开关默认关→[]；开→超频违规；熟练度→上限；缺词典不约束）；＋X22-02 法官台词补缺清单（缺键 → []）。"""
import pytest
from engine import speech_rules as S
def test_d05_skeleton_positive_negative_boundary():
    """三段通过（正例）；两段缺段（反例）；四段超段（边界）；空串报空发言。"""
    ok = "我觉得 3 号发言矛盾。他先说保人后又改票。所以今天我投 3 号。"
    assert S.check_speech(ok) == []
    two = "我觉得 3 号可疑。今天投他。"
    assert any(v.startswith("缺段") for v in S.check_speech(two))
    four = "一。二。三。四。"
    assert any("超过三段" in v for v in S.check_speech(four))
    assert S.check_speech("") == ["空发言"]
def test_d05_forbidden_hits():
    """禁忌命中：百分比（数值）；元描述；场外；科技词（各一正例）；座位号数字不误伤（反例）。"""
    base = "我立场是投 5 号。依据是 5 号发言矛盾。收尾：今天投 5 号。"
    assert S.check_speech(base) == [], "座位号 5 号不得被禁数值误伤"
    assert any("禁数值" in v for v in S.check_speech("我有 60% 把握。依据是票型。收尾投 5 号。"))
    assert any("元描述" in v for v in S.check_speech("我的发言逻辑链是这样的。依据是票型。收尾投 5 号。"))
    assert any("场外" in v for v in S.check_speech("你别贴脸。依据是票型。收尾投 5 号。"))
    assert any("科技词" in v for v in S.check_speech("我是 AI。依据是票型。收尾投 5 号。"))
def test_d05_rewrite_hint_and_judge_lines():
    """重写提示带缺段与命中词；法官台词脚本在场（键缺返回空串）。"""
    h = S.rewrite_hint(["缺段：仅 2/3 段（立场/依据/收尾）", "禁场外：贴脸"])
    assert "缺段" in h and "贴脸" in h
    assert S.judge_line("night_start") == "天黑请闭眼。"
    assert S.judge_line("nonexistent") == ""
def test_d05_rhythm_roles_reference():
    """节奏角色：1 定性、9 压轴、10 中二、12 收口在场（仅评估参考）；未配置座位返回空串。"""
    assert S.rhythm_role(1) == "定性" and S.rhythm_role(9) == "压轴"
    assert S.rhythm_role(10) == "中二" and S.rhythm_role(12) == "收口"
    assert S.rhythm_role(99) == ""
# ── v22.0-snap-007 ──
def test_x2202_judge_script_no_missing_keys():
    """X22-02（正例）：代码读取的 12 个法官台词键全部在表（missing == []）；（边界）自定义键表缺键列入 missing。"""
    st = S.judge_script_status()
    assert st["missing"] == [], st["missing"]
    assert set(st["used"]) <= set(st["present"])
    assert S.judge_script_status(["night_start", "no_such_key"])["missing"] == ["no_such_key"]
def test_c2209_slang_guard_default_off_and_cap():
    """C22-09：开关默认关 → []（正例）；开→黑话超频记违规（反例）；熟练度→上限（新手 1／熟练 2／老手 3）（边界）。"""
    text = "金水查杀悍跳倒钩冲锋深水划水撕徽" * 3
    assert S.check_slang(text, "doujie") == []
    monkey = pytest.MonkeyPatch()
    try:
        monkey.setattr(S, "SLANG_GUARD", True)
        if not S.slang_terms():
            assert S.check_slang(text, "doujie") == [], "缺词典→不约束"
        else:
            assert S.check_slang(text, "nobody"), "黑话超频必须记违规"
            assert S.check_slang("我觉得3号可疑，投3号。", "nobody") == []
            assert S.slang_cap("nobody") == 1
        lvl = (S.load_slang().get("proficiency") or {})
        if lvl:
            for slug, name in lvl.items():
                assert S.slang_cap(slug) in (1, 2, 3)
    finally:
        monkey.undo()
