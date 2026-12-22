# -*- coding: utf-8 -*-
r"""座位号解析统一出口（返工批 v1.2 C-01）：全场唯一解析口径，替换散落的 re.search(r"(\d+)")。
- 接受 "X号" / "X" / "归票X号" 等文本中的座位号；cands 校验；allow_zero 由调用方解释
- 动词语义解析（决斗X号/移交X号/毒X号/带X号）保留各自正则——动词是语义必需，不纳入本模块
- P-02/B-68：否定词表 _NEG_WORDS；is_negated(verb) 扫句首到动词整段；negates 扫小句起点到动词整段；
  parse_seat 数字之前含否定词即拒绝。口径：'不是，我自爆' 判否定（假阴性，接受）
- B-87：五函数签名自带参数与返回注解
- B-3（snap-004）：动词在场优先取动词后的目标（"我觉得3号可疑，归票5号"→5）；无动词命中取首个数字
- v22.0-snap-007（Z-16）：新增 affirmed(text, term)——term 出现且其所在小句无否定即"肯定提及"
  （'我不是女巫，我是预言家'→预言家 True；'我不是预言家'→False）；供跳身份触发点复用"""
import re

_SEAT = re.compile(r"(\d+)\s*号?")
_VERB_SEAT = re.compile(r"(?:归票|票给|投给|刀|守|学|验|查|摄|毒|救|决斗|移交|带走|带|恐惧|投)\s*(\d+)\s*号?")  # B-3
_NEG_WORDS = ("不", "别", "没", "无需", "不用", "拒绝", "反对", "放弃")  # 唯一否定词表（B-68）
_NEG_PREFIX = re.compile(r"^(不|别|没|无需|不用|拒绝|反对|放弃)")
_CLAUSE_BREAK = "，,。！？；;、"


def _has_neg(seg: str) -> bool:
    """seg 内含任一否定词即真（唯一词表 _NEG_WORDS）。"""
    return any(w in seg for w in _NEG_WORDS)


def _neg_before(t: str, pos: int) -> bool:
    """小句起点（pos 之前最近的句读符之后；无则句首）到 pos 的整段含否定词即真。"""
    start = max(t.rfind(ch, 0, pos) for ch in _CLAUSE_BREAK) + 1
    return _has_neg(t[start:pos])


def is_negated(text: str | None, verb: str | None = None) -> bool:
    """整体否定判定（P-02/B-68）。输入：决策原文、可选动词；输出：bool；不抛。
    verb 给定：扫描句首到该动词首次出现位置之间的整段（含句读符）——'我拒绝自爆'→True；
    verb 未给定：沿用前缀判定——'不自爆'/'不上'/'反对刀7号'/'别上'→True；
    空串 → False；动词不在文本中 → False。"""
    t = str(text or "").strip()
    if not t:
        return False
    if verb is None:
        return bool(_NEG_PREFIX.match(t))
    m = re.search(re.escape(verb), t)
    if not m:
        return False
    return _has_neg(t[:m.start()])


def negates(text: str | None, verb: str) -> bool:
    """动词否定判定（P-02/B-68）。输入：原文、动词；输出：bool；不抛。
    verb 每次出现位置之前、同一小句内（上一句读符之后）含否定词即为否定：
    '不带走5号'→negates('带走')=True；'自爆不带走5号'→True；'自爆带走5号'→False；
    '我觉得他可疑，自爆带走5号'→False（'自爆'另起小句，'不'在上一小句）。"""
    t = str(text or "")
    for m in re.finditer(re.escape(verb), t):
        if _neg_before(t, m.start()):
            return True
    return False


def parse_seat(raw: str | None, cands: list[int] | None = None, allow_zero: bool = False) -> int | None:
    """从决策原文解析座位号。输入：原文、可选候选、allow_zero；输出：int 或 None；不抛。
    无数字 → None；0 在 allow_zero=False 时 → None；cands 给定时不在候选 → None。
    P-02（第九家族＋B-68 句中否定）：否定文本（不学5号/不守5号/不刀5号/不归票5号/不带5号/我拒绝学5号）
    → None——否定词出现在数字之前（句首到目标整段）一律拒绝；调用方按"未给合法目标"处理
    （可选行动＝跳过；强制行动＝重问）。
    B-3（snap-004）：动词在场优先取动词后的目标（"我觉得3号可疑，归票5号"→5）；无动词命中取首个数字。"""
    s = str(raw or "")
    m = _VERB_SEAT.search(s) or _SEAT.search(s)  # B-3：动词在场优先取其目标
    if not m:
        return None
    if is_negated(s) or _has_neg(s[:m.start()]):
        return None
    t = int(m.group(1))
    if t == 0:
        return 0 if allow_zero else None
    if cands is not None and t not in cands:
        return None
    return t


def affirmed(text: str | None, term: str) -> bool:
    """肯定提及判定（Z-16）。输入：原文、词；输出：bool——term 出现且该出现所在小句无否定词即真；
    '我不是预言家'→False；'我不是女巫，我是预言家'→True；'别跳预言家'→False；不抛。"""
    t = str(text or "")
    if not term or term not in t:
        return False
    return not negates(t, term)
