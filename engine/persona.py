# -*- coding: utf-8 -*-
"""D-06 人设系统核心（v21.0 snap-004 层 2）：加载／校验／AI 属性守卫／三处文本修正／分层注入预算。
契约：
- load_card(slug) -> dict（personas/<slug>.yaml）；load_all() -> {slug: card}；缺文件返回 {}（不抛）。
- validate_card(card) -> list[str]（按 personas/schema.json：必需字段／类型／枚举／additionalProperties）。
- validate_relationships(data, slugs) -> list[str]（AI↔AI 必须双向声明；值域 [0,1]；端点在 slugs 或 human）。
- validate_all() -> list[str]（15 张在场＋每张渲染 ≤1200 字＋渲染不含社区名与科技词＋关系网合法）。
AI 属性守卫三层：提示词层（渲染末尾铁律句）／输出层（agents.persona.filter_output）／校验层（scan_tech）。
三处文本修正（任务书 §7.2）：小肥鱼"算力不够"→"脑子转不过来"；小欧两处（见 TEXT_FIXES）。
分层预算：常驻（core_identity＋personality_core＋game_contrast）600–800；行为（dialogue_examples＋game_speech）200–300；
按需（appearance／life_details／skills／soul_traits）默认不注入；总量 ≤ 1200 字/人。
v22.0-snap-007（阶段 9）：
- S22-01（E-10）：模块级 _cache 全局改 CardStore（显式注入：set_store／store／clear_cache；load_card／load_all／load_relationships 签名不变，默认仓仍为模块单例）。
- Z-13：render_block 硬截切碎 guard——先截行为层、再软截正文（句末优先），guard 固定在末尾且永不被切；删除源文死变量 tail。
- 死配置登记：RESIDENT/BEHAVIOR/ON_DEMAND_FIELDS 保留为预算说明常量（无代码消费者，登记在 enums.DEAD_CONFIG）。"""
from __future__ import annotations
import json
import pathlib
import re
import yaml
ROOT = pathlib.Path(__file__).resolve().parents[1]
P_DIR = ROOT / "personas"
SCHEMA = P_DIR / "schema.json"
RELS = P_DIR / "relationships.yaml"
CAP = 1200
RESIDENT_FIELDS = ("core_identity", "personality_core", "game_contrast")
BEHAVIOR_FIELDS = ("dialogue_examples", "game_speech")
ON_DEMAND_FIELDS = ("appearance", "life_details", "skills", "soul_traits")
TECH_WORDS = ("AI", "人工智能", "大模型", "语言模型", "算力", "算法", "数据集", "参数量", "程序生成", "机器学习")
TECH_RE = re.compile("|".join(re.escape(w) for w in TECH_WORDS))

GUARD = "\n【铁律】绝不体现任何 AI 或科技属性；社区名与外号不得出现在发言中。"  # 铁律句：渲染末尾固定；校验层豁免（守卫本身不算科技词）
TEXT_FIXES = {  # 任务书 §7.2 三处修正（转换时自动应用）
    "xiaofeiyu": {"算力不够": "脑子转不过来"},
    "xiaou": {"在 AI 娘中常处于管事地位": "在众人中常处于管事地位", "那是为了性能": "那是为了效率"},
}


class CardStore:
    """S22-01：卡仓——替代模块级 _cache 全局（显式注入：set_store 换仓、clear_cache 清空；默认仓为模块单例）。"""
    def __init__(self) -> None:
        self._cards: dict = {}
        self._rels: dict | None = None

    def load(self, slug: str) -> dict:
        if slug in self._cards:
            return self._cards[slug]
        p = P_DIR / f"{slug}.yaml"
        if not p.exists():
            return {}
        card = _apply_fixes(slug, yaml.safe_load(p.read_text(encoding="utf-8")) or {})
        self._cards[slug] = card
        return card

    def load_all(self) -> dict:
        out = {}
        for p in sorted(P_DIR.glob("*.yaml")):
            if p.name == "relationships.yaml":
                continue
            out[p.stem] = self.load(p.stem)
        return out

    def relationships(self) -> dict:
        if self._rels is None:
            self._rels = load_relationships()
        return self._rels

    def clear(self) -> None:
        self._cards = {}
        self._rels = None


_store = CardStore()


def set_store(s: CardStore) -> None:
    """显式注入卡仓（测试/评测用）。"""
    global _store
    _store = s


def store() -> CardStore:
    """当前卡仓。"""
    return _store


def clear_cache() -> None:
    """清空当前仓（人设文件变更后调用）。"""
    _store.clear()


def _schema() -> dict:
    return json.loads(SCHEMA.read_text(encoding="utf-8"))


def _apply_fixes(slug: str, card: dict) -> dict:
    fixes = TEXT_FIXES.get(slug, {})
    if not fixes:
        return card

    def fix(v):
        if isinstance(v, str):
            for a, b in fixes.items():
                v = v.replace(a, b)
            return v
        if isinstance(v, list):
            return [fix(x) for x in v]
        if isinstance(v, dict):
            return {k: fix(x) for k, x in v.items()}
        return v
    return fix(card)


def load_card(slug: str) -> dict:
    """加载一张人设卡（yaml→dict，应用三处文本修正）；缺文件返回 {}；yaml 语法错抛 YAMLError（校验层可见）。"""
    return _store.load(slug)


def load_all() -> dict:
    """加载全部人设卡 {slug: card}（目录内 *.yaml，排除 relationships.yaml）；无文件返回 {}。"""
    return _store.load_all()


def load_relationships() -> dict:
    """加载关系网；缺文件返回 {"relations": [], "human": {"slug": "human"}}。"""
    if not RELS.exists():
        return {"relations": [], "human": {"slug": "human"}}
    return yaml.safe_load(RELS.read_text(encoding="utf-8")) or {"relations": []}


def validate_card(card: object, schema: dict | None = None) -> list[str]:
    """按 schema.json 校验一张卡：必需字段／类型／枚举／未知字段。输入：卡、可选 schema；输出：错误列表；不抛。"""
    s = schema or _schema()
    errs = []
    if not isinstance(card, dict):
        return ["卡非 dict"]
    for k in s.get("required", []):
        if k not in card:
            errs.append(f"缺必需字段 {k}")
    props = s.get("properties", {})
    for k, v in card.items():
        if k not in props and s.get("additionalProperties") is False:
            errs.append(f"未知字段 {k}")
            continue
        spec = props.get(k, {})
        t = spec.get("type")
        if t and not _type_ok(v, t):
            errs.append(f"{k} 类型应为 {t}")
        if "enum" in spec and v not in spec["enum"]:
            errs.append(f"{k} 不在枚举 {spec['enum']}")
    return errs


def _type_ok(v, t: str) -> bool:
    return {"string": isinstance(v, str), "array": isinstance(v, list), "object": isinstance(v, dict), "number": isinstance(v, (int, float)) and not isinstance(v, bool)}.get(t, True)


def validate_relationships(data: dict, slugs: set) -> list[str]:
    """关系网校验：端点在 slugs∪{human}；数值 [0,1]；AI↔AI 边必须双向声明（不对称即报错）。"""
    errs = []
    edges = {(e.get("from"), e.get("to")) for e in data.get("relations", []) if isinstance(e, dict)}
    for e in data.get("relations", []):
        if not isinstance(e, dict):
            errs.append("关系边非 dict")
            continue
        f, t = e.get("from"), e.get("to")
        for end in (f, t):
            if end not in slugs and end != "human":
                errs.append(f"端点 {end} 不在人设集")
        for k in ("protect", "coop", "rivalry"):
            v = e.get(k, 0)
            if not isinstance(v, (int, float)) or isinstance(v, bool) or not (0 <= v <= 1):
                errs.append(f"{f}->{t} 的 {k} 不在 [0,1]")
        if f in slugs and t in slugs and (t, f) not in edges:
            errs.append(f"关系不对称：{f}->{t} 有、{t}->{f} 无（值可不对称，声明须成对）")
    return errs


def scan_tech(text: str) -> list[str]:
    """科技词扫描（校验层）：返回命中的词表。"""
    return sorted({m.group(0) for m in TECH_RE.finditer((text or "").replace(GUARD, ""))})  # D-06：铁律句豁免


def _soft_cut(text: str, cap: int) -> str:
    """正文软截：句末（。！？；）优先，取不到则硬截加省略号。"""
    if len(text) <= cap:
        return text
    cut = text[:cap]
    for i in range(len(cut) - 1, max(0, cap - 150), -1):
        if cut[i] in "。！？；":
            return cut[:i + 1]
    return cut[:cap - 1].rstrip() + "…"  # Z-13：补省略号后不得超预算


def render_block(card: dict, rel_lines: list[str] | None = None, include_behavior: bool = True) -> str:
    """渲染人设块：常驻层（身份／性格／反差）＋关系行＋行为层（对话示例／游戏发言）；按需层默认不注入。
    末尾铁律句（提示词层守卫）。总量 ≤ CAP：超预算先截行为层、再软截正文（Z-13：guard 固定在末尾，永不被切）。"""
    name = card.get("name", "?")
    own = set(card.get("community_names") or [])  # D-06：社区名/外号不进提示词（铁律所禁，注入即诱导）
    nick = [n for n in card.get("called_by_others", []) if not any(cn in n for cn in own)]  # D-06：含黑名单词的外号（如"欧老板"）也不进提示词
    lines = [f"你是{name}。自称{card.get('self_address', '我')}；别人叫你：{'、'.join(nick or [name])}。"]
    calls = {k: v for k, v in (card.get("calls_others") or {}).items() if not any(cn in k or cn in v for cn in own)}
    if calls:
        lines.append("你叫别人：" + "；".join(f"{k}={v}" for k, v in calls.items()) + "。")
    if card.get("relationship_to_human"):
        lines.append(f"与 11 号（人类）的关系：{card['relationship_to_human']}；你叫{card.get('calls_human', '他/她')}。")
    lines += [f"核心身份：{card.get('core_identity', '')}", f"性格与行为核心：{card.get('personality_core', '')}", f"游戏表现反差：{card.get('game_contrast', '')}"]
    lines += list(rel_lines or [])
    body = "\n".join(lines)
    behavior = ""
    if include_behavior:
        ex = card.get("dialogue_examples") or []
        gs = card.get("game_speech") or []
        behavior = "\n对话示例：" + "／".join(ex[:2]) + "\n游戏发言：" + "／".join(gs[:2])
    guard = "\n【铁律】绝不体现任何 AI 或科技属性；社区名与外号不得出现在发言中。"
    budget = CAP - len(guard)
    if len(body) + len(behavior) > budget:
        behavior = behavior[:max(0, budget - len(body))]
    if len(body) + len(behavior) > budget:
        behavior = ""
        body = _soft_cut(body, budget)
    return body + behavior + guard


def relation_lines(data: dict, slug: str) -> list[str]:
    """生成某人的关系行（出边＋入边，各带数值语义）；供 render_block 注入与投票/发言倾向计算。"""
    out = []
    for e in data.get("relations", []):
        if e.get("from") == slug:
            out.append(f"你对{e['to']}：{e.get('kind', '')}（护 {e.get('protect', 0)}／配合 {e.get('coop', 0)}／较劲 {e.get('rivalry', 0)}）")
        elif e.get("to") == slug:
            out.append(f"{e['from']}对你：{e.get('kind', '')}（护 {e.get('protect', 0)}／配合 {e.get('coop', 0)}／较劲 {e.get('rivalry', 0)}）")
    return out


def relation_lookup(data: dict, a: str, b: str) -> dict | None:
    """查 a→b 关系边（无则 None）。"""
    return next((e for e in data.get("relations", []) if e.get("from") == a and e.get("to") == b), None)


def validate_all() -> list[str]:
    """D-06 静态验收：15 张在场；每张 schema 合法、渲染 ≤1200、不含社区名与科技词；关系网合法。"""
    errs = []
    cards = load_all()
    if len(cards) != 15:
        errs.append(f"人设卡 {len(cards)}/15（缺：待 ai人设.txt 全文落盘）")
    rels = load_relationships()
    s = _schema()
    for slug, card in cards.items():
        errs += [f"{slug}: {e}" for e in validate_card(card, s)]
        txt = render_block(card, relation_lines(rels, slug))
        if len(txt) > CAP:
            errs.append(f"{slug}: 渲染 {len(txt)} > {CAP}")
        for cn in card.get("community_names") or []:
            if cn in txt:
                errs.append(f"{slug}: 社区名 {cn} 泄入渲染")
        hits = scan_tech(txt)
        if hits:
            errs.append(f"{slug}: 科技词 {hits}")
    errs += [f"关系网: {e}" for e in validate_relationships(rels, set(cards))]
    return errs
