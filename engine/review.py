# -*- coding: utf-8 -*-
"""复盘编排（同行评审制，允许投自己）：档案 → 硬指标 → 同行选票 → 聚合 → 报告 → 沉淀。
v1.2（C-06）：engine 不再反向 import agents——评审 LLM 与选票收集全走 ports 注入。
v20.0 保留：voter_accuracy 分母按非空奖项；render_report LVP 空缺优先渲染 lvp_note。
v21.0 收口批（1d-01·P-05/X-21-2）：render_report 对 ok:False 结果先打 reason（含弃权表）。
v21.0 snap-004 层 1（A-06）：复盘结果回写跨局档案经 ports.review_sink() 注入；review 不 import meta。
v21.0 snap-004 层 3（E-01#6）：result 增 hard_dims（九维硬指标逐座）；render_report 增四维明细
（发言/协作/规则/应变）；self_coaching 对四维短板给提示。
v22.0-snap-007（阶段 7）：result 增 extra_dims（E-01 扩展维：模板化／逻辑质量／可回溯／警选参与——Z-54 消费端）；
render_report 四维明细后追加"扩展明细"行；ok:False 与四维明细既有输出不变。"""
import config
from engine import scoring, aggregate, ports

REVIEW_DEFAULT = {"enabled": True, "quorum": 8, "weights": (0.6, 0.4), "human_ballot": False}
REVIEW_DEFAULT.update(getattr(config, "REVIEW", {}))  # 单源化：config.REVIEW 为准


def _review_archive(a, ask, cfg, ballot=None):
    hard_total = {p["pid"]: scoring.hard_total(a, p["pid"]) for p in a.players}
    all_pids = [p["pid"] for p in a.players]
    voters = [p["pid"] for p in a.players if scoring.is_ai(a, p["pid"]) or cfg["human_ballot"]]
    ab = ballot if ballot is None else ab  # noqa: F841 —— 保留原行（见下：None 时取注入通道）
    if ab is None:
        _, ab = ports.review_channels()  # C-06：经注入通道取选票收集器
    if ab is None:
        return {"ok": False, "reason": "评审通道未注入（ports.install_review）", "abstain": {}}
    ballots, abstain = [], {}
    for v in voters:
        others = [p for p in all_pids if p != v]
        b, err = ab(ask, v, scoring.archive_view(a), others, all_pids)
        if b:
            b["voter"] = v  # 回填 voter（自投统计依赖它）
            ballots.append(b)
        else:
            abstain[v] = err
    if len(ballots) < cfg["quorum"]:
        return {"ok": False, "reason": f"有效票 {len(ballots)} < 法定 {cfg['quorum']}", "abstain": abstain}
    result = aggregate.finalize(ballots, hard_total, cfg["weights"])
    result["ok"] = True
    result["abstain"] = abstain
    result["hard_dims"] = {p["pid"]: scoring.hard_scores(a, p["pid"]) for p in a.players}  # E-01#6 九维逐座
    result["extra_dims"] = scoring.extra_dims_of(a) if not a.extra_dims else a.extra_dims  # v22：扩展维（旧存档缺→重算）
    ks = [k for k in ("mvp", "svp", "lvp") if result.get(k) is not None]
    result["voter_accuracy"] = {
        b["voter"]: round(sum(b[k] == result[k] for k in ks) / len(ks), 2) if ks else 1.0
        for b in ballots}
    result["self_votes"] = {
        "mvp": sum(1 for b in ballots if b["mvp"] == b["voter"]),
        "svp": sum(1 for b in ballots if b["svp"] == b["voter"]),
        "lvp": sum(1 for b in ballots if b["lvp"] == b["voter"])}
    result["self_coaching"] = {pid: self_coaching(d) for pid, d in result["peer_dims"].items()}
    sink = ports.review_sink()
    if sink is not None:
        sink(a, result)  # A-06：复盘结果回写跨局档案经注入（未注入则跳过）
    return result


def run_review(g, ask=None, cfg=None, ballot=None) -> dict:
    """从 Game 对局复盘（终局调用）。ask/ballot 未传时经 ports 注入通道取。"""
    cfg = {**REVIEW_DEFAULT, **(cfg or {})}
    if ask is None or ballot is None:
        ch_ask, ch_ballot = ports.review_channels()
        ask = ask or ch_ask
        ballot = ballot or ch_ballot
    if ask is None:
        return {"ok": False, "reason": "评审通道未注入（ports.install_review）"}
    return _review_archive(scoring.build_archive(g), ask, cfg, ballot)


def review_game(a, ask=None, cfg=None, ballot=None) -> dict:
    """postgame 入口：对已建好的档案复盘。"""
    cfg = {**REVIEW_DEFAULT, **(cfg or {})}
    if ask is None or ballot is None:
        ch_ask, ch_ballot = ports.review_channels()
        ask = ask or ch_ask
        ballot = ballot or ch_ballot
    if ask is None:
        return {"ok": False, "reason": "评审通道未注入（ports.install_review）"}
    return _review_archive(a, ask, cfg, ballot)


def self_coaching(dims: dict) -> str:
    """0 token 自我复盘：找最低维度，给一句改进建议（含 E-01 四维）。"""
    if not dims:
        return "无评分数据"
    worst = min(dims, key=dims.get)
    tips = {"mind": "抗压与伪装是短板，被查杀时先稳住发言再反打",
            "logic": "投票命中率偏低，归票前先复核票型",
            "lead": "带队存在感不足，关键轮次要明确归票",
            "speech": "发言结构不达标：三段式（立场/依据/收尾），禁数值",
            "team": "协作不足：狼要跟刀口，好人要跟警长归票",
            "rules": "规则违规偏多：避免非法格式与禁数值",
            "adapt": "应变不足：警长改归票后要跟新归票"}
    return tips.get(worst, f"当前最弱项是 {worst}（{dims[worst]:.0f}分），下局重点补强")


def render_report(result: dict, personas: dict) -> str:
    name = lambda p: f"{p}号·{personas.get(p, '?')}"  # noqa: E731
    if result.get("ok") is False:  # P-05（X-21-2）：复盘失败先打原因，不走进奖项字段
        abst = result.get("abstain") or {}
        return "=== 复盘失败 ===\n原因：" + str(result.get("reason")) + (f"\n弃权：{abst}" if abst else "")
    lines = ["=== 复盘报告（同行评审制）==="]
    for k, label in (("mvp", "MVP"), ("svp", "SVP"), ("lvp", "LVP")):
        if result.get(k) is None:
            note = result.get("lvp_note") if k == "lvp" else None
            lines.append(f"{label}: 空缺（{note or '票数不足'}）")
        else:
            c = result["counts"][k].get(result[k], 0)
            total = sum(result["counts"][k].values())
            lines.append(f"{label}: {name(result[k])} Borda {result['borda'].get(result[k], 0)} "
                         f"| {label}票 {c}/{total}")
    if result.get("self_votes"):
        sv = result["self_votes"]
        lines.append(f"自投票: MVP {sv['mvp']} 张 | SVP {sv['svp']} 张 | LVP {sv['lvp']} 张")
    if result.get("abstain"):
        lines.append(f"弃权: {result['abstain']}")
    acc = result.get("voter_accuracy", {})
    if acc:
        lines.append("评审准确率: " + " | ".join(f"{p}号 {v:.2f}" for p, v in acc.items()))
    hd = result.get("hard_dims") or {}
    if hd:  # E-01#6：四维明细（发言/协作/规则/应变）——报告字段静态可读
        lines.append("四维明细（发言/协作/规则/应变）:")
        for pid, d in hd.items():
            lines.append(f" {name(pid)}: 发言{d.get('speech', 0):.0f} 协作{d.get('team', 0):.0f} "
                         f"规则{d.get('rules', 0):.0f} 应变{d.get('adapt', 0):.0f}")
    ed = result.get("extra_dims") or {}
    if ed:  # v22：扩展明细（模板化／逻辑质量／可回溯／警选参与——Z-54 消费端）
        lines.append("扩展明细（模板化/逻辑质量/可回溯/警选参与）:")
        for pid, d in ed.items():
            e = d.get("election") or {}
            lines.append(f" {name(pid)}: 模板化{d.get('template', 0):.0f} 逻辑质量{d.get('logic_quality', 0):.0f} "
                         f"可回溯{d.get('groundedness', 0):.0f} "
                         f"警选{'上警' if e.get('ran') else '未上警'}/投票{e.get('votes', 0)}")
    return "\n".join(lines)
