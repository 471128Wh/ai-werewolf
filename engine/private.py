# -*- coding: utf-8 -*-
"""A-04 私密信息注册表（v21.0 snap-004 层 1）：所有"按角色/按人"的私密信息渲染走统一入口。
契约：register(key, fn)；fn(g, viewer) -> list[str]（不适用返回 []）；render(g, viewer, keys=None) -> list[str]。
门控对齐 P-06/V-03：本模块只决定"谁看得到什么"（数据面）；UI 日志门控仍在各写点（comm 面）。
prompts.private_info 的角色条目全部改为经本模块渲染（输出串与基线逐字一致——test_boundary 守卫）。
X-02（随 A-04）：恐惧条目对 AI 也渲染（night_log kind="恐惧" target==viewer）——AI 次日知为何没行动。
B-7：机械狼学习查验结果渲染（kind"学习验"）。
铁律：engine 不 import agents（黑板 channel_text 留在 prompts，本模块不渲染黑板）；performed 永不读取。"""
from __future__ import annotations
import config
from engine.state import known_wolves

_REGISTRY: dict[str, object] = {}


def register(key: str, fn) -> None:
    """登记渲染器（键唯一；重复登记即覆盖——测试可替换）。输入：键、fn(g, viewer)->list[str]；输出：None。"""
    _REGISTRY[key] = fn


def keys() -> list:
    """已登记键（登记顺序＝渲染顺序）。"""
    return list(_REGISTRY)


def rest_keys() -> list:
    """除 teammates 外的键（prompts 先渲染队友行、后渲染其余条目）。"""
    return [k for k in _REGISTRY if k != "teammates"]


def render(g, viewer, keys=None) -> list[str]:
    """按登记顺序渲染私密条目。输入：g、viewer、可选键列表；输出：list[str]（不适用条目为空）；不抛。"""
    out: list[str] = []
    for k in (keys if keys is not None else _REGISTRY):
        for line in _REGISTRY[k](g, viewer):
            out.append(line)
    return out


# ── 渲染器（输出串与 v20.1 prompts.private_info 逐字一致）──
def _teammates(g, v):
    if v.role in config.SMALL_WOLF_ROLES:
        return ["【队友】你不知道队友是谁（互不知晓）；队友也不知道你"]
    if v.role in config.WOLF_TEAM_ROLES:
        mates = known_wolves(g, v.id)
        return ["【队友】" + ("、".join(f"{m}号" for m in mates) if mates else "无"), f"【狼队策略】本局：{g.get('wolf_strategy') or '未定'}；预设悍跳位：{g.get('wolf_jumper') or '无'}"]
    return []


def _seer(g, v):
    if v.role != "预言家":
        return []
    checks = [e for e in g["night_log"] if e.get("kind") == "验" and e.get("actor") == v.id]
    return ["【验人记录】" + "；".join(f"第{e['night']}夜{e['target']}号={e['result']}" for e in checks)] if checks else []


def _medium(g, v):
    if v.role != "通灵师":
        return []
    checks = [e for e in g["night_log"] if e.get("kind") == "通灵" and e.get("actor") == v.id]
    return ["【通灵记录】" + "；".join(f"第{e['night']}夜{e['target']}号={e['result']}" for e in checks)] if checks else []


def _gargoyle(g, v):
    if v.role != "石像鬼":
        return []
    checks = [e for e in g["night_log"] if e.get("kind") == "石像鬼查" and e.get("actor") == v.id]
    return ["【查验记录】" + "；".join(f"第{e['night']}夜{e['target']}号={e['result']}" for e in checks)] if checks else []


def _gravekeeper(g, v):
    if v.role != "守墓人":
        return []
    # 守墓人 v2.4（G-1/G-5/G-6）：验尸记录只含阵营——绝不渲染具体身份
    gks = [e for e in g["night_log"] if e.get("kind") == "守墓" and e.get("actor") == v.id]
    parts = [f"第{e['night']}夜：无信息" if e.get("target") is None else f"第{e['night']}夜验{e['target']}号={e.get('result', '?')}" for e in gks[-4:]]
    return ["【验尸记录（仅知阵营）】" + "；".join(parts)] if parts else []


def _witch_potion(g, v):
    if v.role != "女巫":
        return []
    out = [f"【药】解药{'有' if v.flags.get('antidote') else '无'}，毒药{'有' if v.flags.get('poison') else '无'}"]
    acts = [e for e in g["night_log"] if e.get("actor") == v.id and e.get("kind") in ("救", "毒")]
    if acts:
        out.append("【用药记录】" + "；".join(f"第{e['night']}夜{e['kind']}{e['target']}号" for e in acts))
    return out


def _knife_told(g, v):
    # C-02：被恐惧夜仍知刀口（读法 A）——仅条目 actor 可见
    told = [e for e in g["night_log"] if e.get("kind") == "刀口告知" and e.get("actor") == v.id]
    if not told:
        return []
    return ["【被恐惧夜的刀口告知】" + "；".join(f"第{e['night']}夜刀口{e['target']}号（当夜无法用药）" for e in told[-3:])]


def _fear_told(g, v):
    # X-02（snap-004）：恐惧条目对 AI 也渲染——被恐惧者（target==viewer）知为何当夜没行动
    fs = [e for e in g["night_log"] if e.get("kind") == "恐惧" and e.get("target") == v.id]
    if not fs:
        return []
    return ["【被恐惧记录】" + "；".join(f"第{e['night']}夜你被梦魇恐惧（当夜技能失效）" for e in fs[-3:])]


def _guard_last(g, v):
    if v.role != "守卫":
        return []
    return [f"【上晚守护】{g['guard_last'] if g['guard_last'] else '无'}"]


def _dream_last(g, v):
    if v.role != "摄梦人":
        return []
    return [f"【昨夜摄梦】{g['dreamer'] if g['dreamer'] else '无'}"]


def _mech_learned(g, v):
    if v.role != "机械狼" or not g["mech_learned"]:
        return []
    usable = g["day"] > g["mech_learn_night"] or g["mech_learned"] == "猎人"
    out = [f"【学习状态】已学习 {g['mech_learned']}" f"（{'已生效' if usable else '次夜生效'}）"]
    if g["mech_learned"] == "守卫" and g["mech_guard_used"]:
        out.append("【学习守护】已用掉（整局一次）")
    if g["mech_learned"] == "女巫" and g["mech_poison_used"]:
        out.append("【学习毒药】已用掉")
    if g["mech_learned"] == "通灵师":
        out.append("【学习查验】次夜起每晚可验具体身份" + ("" if usable else "（次夜生效）"))
    if g["mech_learned"] == "狼人":
        out.append("【双刀】" + ("已用" if g["mech_double_used"] else "解锁当夜可用一次"))
    return out


def _mech_unlearned(g, v):
    if v.role != "机械狼" or g["mech_learned"]:
        return []
    return ["【学习状态】尚未学习（全场一次，任意一夜；次夜生效，学枪当夜生效）"]


def _mech_check(g, v):
    # B-7：学习查验结果渲染（N-5 功能补全）
    if v.role != "机械狼":
        return []
    cks = [e for e in g["night_log"] if e.get("kind") == "学习验" and e.get("actor") == v.id]
    return ["【学习查验记录】" + "；".join(f"第{e['night']}夜{e['target']}号={e['result']}" for e in cks[-4:])] if cks else []


def _wolf_plan(g, v):
    if v.role not in config.WOLF_TEAM_ROLES:
        return []
    wp = g.get("wolf_plan")
    if not (wp and wp.get("day") == g["day"]):
        return []
    return ["【狼队本夜计划】刀口" + (f"{wp['knife']}号" if wp.get('knife') else "空刀") + "；分工：" + "；".join(wp.get("roles") or [])]


def _knife_results(g, v):
    if v.role not in config.WOLF_TEAM_ROLES or not g.get("knife_results"):
        return []
    kr = g["knife_results"][-1]
    res = "已死亡" if kr["died"] else "存活（刀被挡下）"
    return [f"【最近刀口结果】第{kr['day']}夜刀{kr['target']}号→{res}。引用刀口战果必须以此为准，禁止编造。"]


for _k, _fn in (("teammates", _teammates), ("seer", _seer), ("medium", _medium), ("gargoyle", _gargoyle), ("gravekeeper", _gravekeeper), ("witch_potion", _witch_potion), ("knife_told", _knife_told), ("fear_told", _fear_told), ("guard_last", _guard_last), ("dream_last", _dream_last), ("mech_learned", _mech_learned), ("mech_unlearned", _mech_unlearned), ("mech_check", _mech_check), ("wolf_plan", _wolf_plan), ("knife_results", _knife_results)):
    register(_k, _fn)
