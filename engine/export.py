# -*- coding: utf-8 -*-
"""N22-03 对局导出与分享（v22.0-snap-007，P1）：三导出＋脱敏。
契约（零 LLM、只读、不抛）：
- desensitize(obj) -> 拷贝：递归替换密钥/邮箱样式串为"[已脱敏]"（与 cassette.desensitize 同口径）。
- to_json(g) -> str：g.to_dict()＋eval_meta 决策快照/事件（脱敏）。
- to_markdown(g) -> str：标题＋结局＋按天时间线＋发言节选。
- to_html(g) -> str：自包含 HTML（转义；无脚本）。
消费：web /api/export/<fmt>。"""
from __future__ import annotations
import html
import json
import re
from engine import glog, timeline
_SENS = re.compile(r"(sk-[A-Za-z0-9]{6,}|api[_-]?key[\"'\s:=]+[^\s\"']+|[\w.+-]+@[\w-]+\.[\w.]+)")


def desensitize(obj):
    """递归脱敏：字符串内密钥/邮箱样式串→[已脱敏]；容器拷贝（不改原对象）。"""
    if isinstance(obj, str):
        return _SENS.sub("[已脱敏]", obj)
    if isinstance(obj, dict):
        return {desensitize(k): desensitize(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [desensitize(x) for x in obj]
    return obj


def _bundle(g) -> dict:
    d = g.to_dict()
    _st = d.get('state') if isinstance(d.get('state'), dict) else d  # N22-03：分享只留公开记录——狼队黑板/计划不导出
    if isinstance(_st, dict):
        for _k in ('wolf_channel', 'wolf_plan'):
            _st.pop(_k, None)
    d["decisions"] = glog.query(g)
    d["timeline"] = timeline.build(g)
    return desensitize(d)


def to_json(g) -> str:
    return json.dumps(_bundle(g), ensure_ascii=False, indent=1)


def to_markdown(g) -> str:
    d = _bundle(g)
    lines = [f"# 对局回放：{d['board_id']}", "", f"胜方：{d.get('winner') or '烂局'}", "", "## 时间线"]
    lines += [f"- D{e.get('day') or 0} [{e['kind']}] {e['text']}" for e in d["timeline"]]
    lines += ["", "## 发言"]
    lines += [f"- D{s.get('day')} {s.get('pid')}号[{s.get('tag') or '发言'}] {str(s.get('text'))[:120]}" for s in d.get("state", {}).get("speeches", [])]
    return "\n".join(lines)


def to_html(g) -> str:
    d = _bundle(g)
    rows = "".join(f"<tr><td>D{e.get('day') or 0}</td><td>{html.escape(str(e['kind']))}</td><td>{html.escape(str(e['text']))}</td></tr>" for e in d["timeline"])
    return (f"<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'><title>对局 {d['board_id']}</title></head>"
            f"<body><main><h1>对局 {html.escape(d['board_id'])}：{html.escape(str(d.get('winner') or '烂局'))}</h1>"
            f"<table border='1'><tr><th>天</th><th>事件</th><th>内容</th></tr>{rows}</table></main></body></html>")
