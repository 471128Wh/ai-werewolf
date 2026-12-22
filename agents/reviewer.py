# -*- coding: utf-8 -*-
"""无源件补写（v3.15 M-09）｜契约来源：消费方 review（选票收集器）／postgame／web＋测试（test_review 2 例／test_p05）。
同行评审选票：ask_ballot(ask, voter, view, others, all_pids) -> (ballot|None, err|None)——解析失败弃权不抛。"""
from __future__ import annotations
import json
from engine import aggregate

_PROMPT = ("你是狼人杀复盘评审，座位号 {voter}。根据上帝视角档案为其他玩家打分并投票。"
           "输出 JSON：{\"mvp\":座位号,\"svp\":座位号,\"lvp\":座位号或null,"
           "\"dims\":{\"座位号\":{\"info\":0-100,\"logic\":0-100,\"speech\":0-100,\"mind\":0-100,"
           "\"tactic\":0-100,\"team\":0-100,\"rules\":0-100,\"lead\":0-100,\"adapt\":0-100}}}")


def _pid(v, all_pids):
    if isinstance(v, bool):
        return None
    try:
        t = int(v)
    except (TypeError, ValueError):
        return None
    return t if t in all_pids else None


def _dims(raw, all_pids):
    'JSON 键必为字符串：维度键归一为 int 座位号；非 dict／非法键丢弃。'
    return {_pid(k, all_pids): v for k, v in (raw.items() if isinstance(raw, dict) else []) if _pid(k, all_pids) is not None}


def ask_ballot(ask, voter, view, others, all_pids):
    """收集一张选票。输入：ask(kind, messages)、投票者、档案视图、可选名单、全员名单；输出：(选票或 None, 错误或 None)；不抛。"""
    try:
        payload = json.dumps({"you_are": voter, "others": others, "all_pids": all_pids, "dims": list(aggregate.DIMS), "archive": view}, ensure_ascii=False)
    except (TypeError, ValueError) as e:
        return None, f"解析失败: 档案不可序列化（{type(e).__name__}）"
    messages = [{"role": "system", "content": _PROMPT.replace('{voter}', str(voter))}, {"role": "user", "content": payload}]
    try:
        txt = ask("ballot", messages)
    except Exception as e:  # noqa: BLE001 —— 通道异常按弃权处理，不炸复盘
        return None, f"解析失败: 通道异常（{e}）"
    from agents import llm
    d = llm.parse_json_block(txt) if isinstance(txt, str) else None
    if not isinstance(d, dict):
        return None, "解析失败: 非 JSON 选票"
    b = {"mvp": _pid(d.get("mvp"), all_pids), "svp": _pid(d.get("svp"), all_pids), "lvp": _pid(d.get("lvp"), all_pids), "dims": _dims(d.get("dims"), all_pids)}
    err = aggregate.validate_ballot(b, voter, others)
    if err:
        return None, f"解析失败: {err}"
    return b, None
