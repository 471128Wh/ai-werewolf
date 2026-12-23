# -*- coding: utf-8 -*-
"""C22-03 发言证据链（v22.0-snap-007，P0）：抽取 claim 绑定 event_id；无绑定标"猜测"降权；prompt 给"可引用事实清单"（事前清单）。
契约（纯函数、零 LLM、不抛）：
- Claim 冻结类：pid/day/kind(身份|查验|票型|归票)/value/target/snippet/eid；grounded＝eid 非空。
- fact_sheet(g) -> list[dict]：可引用事实清单（票型／报验／身份声明／死因／归票／警徽流向），eid 稳定可回溯。
- extract_claims(pid, text, day) -> list[Claim]：从一段发言抽 claim（否定句不计——negates）。
- build_claims(g, sheet) -> list[Claim]：全部公开发言的 claim 并绑定 eid。
- check_fact(g, pid, text) -> list[str]：升级版事实核查——引用在清单里有→通过；无→标"猜测（降权）"而非硬拒（memory.validate_speech_facts 仍为硬口径，本函数供 prompts/评分）。
- groundedness(g, pid) -> float：事实类陈述可回溯比例（无 claim → 1.0；scoring 第14包消费）。
消费：ledger（本包）、prompts（第16包：事前清单）、day._polish_speech（第13包）、scoring（第14包）。"""
from __future__ import annotations
import re
from dataclasses import dataclass, replace
from engine import board as B
from engine.parse import negates

_VOTE_CLAIM = re.compile(r"(?:我)?投(?:了)?\s*(\d+)\s*号")
_CALL_CLAIM = re.compile(r"归票\s*(\d+)\s*号")
_CITED_VOTE = re.compile(r"(\d+)\s*号投(?:了)?\s*(\d+)\s*号")
_CITED_CHECK = re.compile(r"(\d+)\s*号(?:报验|验了|说验)\s*(\d+)\s*号")


@dataclass(frozen=True)
class Claim:
    pid: int
    day: int
    kind: str  # 身份 | 查验 | 票型 | 归票
    value: str
    target: int | None
    snippet: str
    eid: str | None = None

    @property
    def grounded(self) -> bool:
        return self.eid is not None


def _as_dict(v) -> dict:
    d = dict(v) if hasattr(v, "keys") else v
    return d if isinstance(d, dict) else {}


def fact_sheet(g) -> list[dict]:
    """可引用事实清单（事前）。输入：g；输出：list[dict{eid,kind,day,pid,target,value}]；不抛。"""
    facts: list[dict] = []
    for v in g.votes:
        d = _as_dict(v)
        if d.get("kind") in B._VOTE_KINDS:
            for vid, tgt in (d.get("ballots") or {}).items():
                facts.append({"eid": f"vote:{d.get('day')}:{d.get('kind')}:{vid}", "kind": "票型", "day": d.get("day"), "pid": int(vid), "target": int(tgt), "value": f"{tgt}号"})
            if d.get("call") and d.get("caller") is not None:
                facts.append({"eid": f"call:{d.get('day')}:{d.get('kind')}:{d.get('caller')}", "kind": "归票", "day": d.get("day"), "pid": int(d["caller"]), "target": int(d["call"]), "value": f"{d['call']}号"})
    for s in B._public_speeches(g):
        pid, day, txt = int(s["pid"]), int(s.get("day") or 0), str(s.get("text") or "")
        for m in B._CHECK.finditer(txt):
            facts.append({"eid": f"check:{day}:{pid}:{m.group(1)}", "kind": "查验", "day": day, "pid": pid, "target": int(m.group(1)), "value": B._norm_check(m.group(2))})
        for m in B._SELF_CLAIM.finditer(txt):
            if not negates(txt, m.group(0)):
                facts.append({"eid": f"claim:{day}:{pid}:{m.group(1)}", "kind": "身份", "day": day, "pid": pid, "target": None, "value": m.group(1)})
    for d in g.deaths:
        facts.append({"eid": f"death:{d.get('day')}:{d.get('pid')}", "kind": "死因", "day": d.get("day"), "pid": int(d["pid"]), "target": None, "value": str(d.get("cause"))})
    for i, e in enumerate(g.get("sheriff_flow") or []):
        facts.append({"eid": f"badge:{i}", "kind": "警徽", "day": None, "pid": int(e.get("from")), "target": e.get("to"), "value": f"{e.get('from')}→{e.get('to')}"})
    return facts


_VILLAGER_CLAIM = re.compile(r"我(?:就|其实|真的|是)(?:一名|一个|本局的)?村民")  # C2202："我是村民"也是身份声明


def extract_claims(pid: int, text: str, day: int) -> list[Claim]:
    """抽取一段发言的 claim。输入：座位、文本、天；输出：list[Claim]（否定句不计）；不抛。"""
    out: list[Claim] = []
    for m in B._SELF_CLAIM.finditer(text):
        if not negates(text, m.group(0)):
            out.append(Claim(pid, day, "身份", m.group(1), None, text[:60]))
    for m in _VILLAGER_CLAIM.finditer(text):  # C2202：狼先装村民、后翻身份，必须被抓
        if not negates(text, m.group(0)):
            out.append(Claim(pid, day, "身份", "村民", None, text[:60]))
    for m in B._CHECK.finditer(text):
        out.append(Claim(pid, day, "查验", B._norm_check(m.group(2)), int(m.group(1)), text[:60]))
    for m in _VOTE_CLAIM.finditer(text):
        if not negates(text, "投"):
            out.append(Claim(pid, day, "票型", f"{m.group(1)}号", int(m.group(1)), text[:60]))
    for m in _CALL_CLAIM.finditer(text):
        if not negates(text, "归票"):
            out.append(Claim(pid, day, "归票", f"{m.group(1)}号", int(m.group(1)), text[:60]))
    return out


def _bind(c: Claim, sheet: list[dict]) -> Claim:
    for f in sheet:
        if f["kind"] == c.kind and f["pid"] == c.pid and f.get("day") == c.day \
                and (c.kind in ("身份", "票型") or f.get("target") == c.target) \
                and (c.kind != "票型" or f.get("target") == c.target):
            return replace(c, eid=f["eid"])
    return c


def build_claims(g, sheet: list[dict] | None = None) -> list[Claim]:
    """全部公开发言的 claim 并绑定 eid。输入：g、可选清单；输出：list[Claim]；不抛。"""
    sheet = sheet if sheet is not None else fact_sheet(g)
    out: list[Claim] = []
    for s in B._public_speeches(g):
        for c in extract_claims(int(s["pid"]), str(s.get("text") or ""), int(s.get("day") or 0)):
            out.append(_bind(c, sheet))
    return out


def check_fact(g, pid: int, text: str) -> list[str]:
    """升级版事实核查（降权口径）。输入：g、发言者、文本；输出：提示列表（有清单记录→通过；无→标猜测）；不抛。"""
    sheet = fact_sheet(g)
    out: list[str] = []
    for m in _CITED_VOTE.finditer(text):
        x, y = int(m.group(1)), int(m.group(2))
        if pid == x:
            continue  # 自己的票由票型记录核对（recall.fact_check 硬口径）
        if not any(f["kind"] == "票型" and f["pid"] == x and f["target"] == y for f in sheet):
            out.append(f"{x}号投{y}号：公开记录里没有（标猜测，降权）")
    for m in _CITED_CHECK.finditer(text):
        x, y = int(m.group(1)), int(m.group(2))
        if pid == x:
            continue
        if not any(f["kind"] == "查验" and f["pid"] == x and f["target"] == y for f in sheet):
            out.append(f"{x}号报验{y}号：无人报过（标猜测，降权）")
    return out


def groundedness(g, pid: int) -> float:
    """事实类陈述可回溯比例（0..1；无 claim → 1.0）。输入：g、座位；输出：float；不抛。"""
    cs = [c for c in build_claims(g) if c.pid == pid]
    if not cs:
        return 1.0
    return round(sum(c.grounded for c in cs) / len(cs), 2)
