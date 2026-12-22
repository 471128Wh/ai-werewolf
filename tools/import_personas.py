# -*- coding: utf-8 -*-
"""D-06 导入工具：ai人设.txt → personas/<slug>.yaml（按现有排版解析；源文本到场后试跑校正——纯迭代未运行）。
排版（据 ai人设.txt 索引摘要）："N. 名字（关系｜职业）" 为卡头；随后 "字段：值" 行；
多值字段以 "／" 或 "｜" 分隔（如 社区名／别人叫我）；"被外号时" 为多条 "叫「X」→…" 以 "；" 分隔。
用法：python tools/import_personas.py ai人设.txt [--out personas/] （--check 只校验不落盘）"""
from __future__ import annotations
import pathlib
import re
import sys
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from engine import persona as P  # noqa: E402

SLUG_BY_NAME = {"豆姐": "doujie", "哈基米": "hajimi", "千问": "qianwen", "小肥鱼": "xiaofeiyu", "小欧": "xiaou", "小G娘": "xiaog", "大肥鱼": "dafeiyu", "小克": "xiaoke", "清言": "qingyan", "小柴": "xiaochai", "克姐": "kejie", "麦麦": "maimai", "小奇": "xiaoqi", "文心": "wenxin", "小豆": "xiaodou"}
FIELD_MAP = {"社区名": "community_names", "自称": "self_address", "别人叫我": "called_by_others", "我叫别人": "calls_others", "核心身份": "core_identity", "外貌细节": "appearance", "性格与行为核心": "personality_core", "生活细节": "life_details", "游戏表现反差": "game_contrast", "专属技能": "skills", "对话示例": "dialogue_examples", "游戏发言": "game_speech", "灵魂特质": "soul_traits"}
_HEAD = re.compile(r"^\s*(\d+)\.\s*(\S+?)\s*[（(](.+?)[）)]\s*$")


def _split_multi(v: str) -> list:
    return [x.strip() for x in re.split(r"[／/｜|]", v) if x.strip()]


def _parse_nickname(v: str) -> list:
    out = []
    for part in re.split(r"[；;]", v):
        m = re.match(r"\s*叫「(.+?)」\s*[→>]\s*(.+)", part)
        if m:
            out.append({"trigger": m.group(1), "response": m.group(2).strip()})
    return out


def parse_source(text: str) -> list[dict]:
    """解析源文本为卡列表（头行+字段行）；无法识别的行忽略并计数（返回外用 warnings）。"""
    cards, cur = [], None
    for line in text.splitlines():
        m = _HEAD.match(line)
        if m and m.group(2) in SLUG_BY_NAME:
            cur = {"slug": SLUG_BY_NAME[m.group(2)], "name": m.group(2)}
            rel = _split_multi(m.group(3))
            if rel:
                cur["relationship_to_human"] = rel[0]
            cards.append(cur)
            continue
        if cur is None or "：" not in line:
            continue
        k, v = line.split("：", 1)
        k, v = k.strip(), v.strip()
        if k == "被外号时":
            cur["nickname_responses"] = _parse_nickname(v)
        elif k in FIELD_MAP:
            key = FIELD_MAP[k]
            if key in ("dialogue_examples", "game_speech"):
                cur[key] = [x for x in re.split(r"[；;]", v) if x.strip()]
            elif key in ("community_names", "called_by_others"):
                cur[key] = _split_multi(v)
            elif key == "calls_others":
                cur[key] = dict(x.split("=", 1) for x in (y.replace("（", "=").replace("）", "").strip() for y in _split_multi(v)) if "=" in x)
            else:
                cur[key] = v
        elif k == "她叫你" or k == "叫你":
            cur["calls_human"] = v
    return [c for c in cards if "core_identity" in c]


def main() -> None:
    if len(sys.argv) < 2:
        print(__doc__)
        return
    src = pathlib.Path(sys.argv[1])
    cards = parse_source(src.read_text(encoding="utf-8"))
    schema = P._schema()
    errs = []
    for c in cards:
        errs += [f"{c.get('slug')}: {e}" for e in P.validate_card(c, schema)]
    if "--check" in sys.argv or errs:
        print("\n".join(errs) or f"✓ {len(cards)} 张通过 schema")
        return
    out = ROOT / "personas"
    out.mkdir(exist_ok=True)
    for c in cards:
        (out / f"{c['slug']}.yaml").write_text(yaml.safe_dump(c, allow_unicode=True, sort_keys=False), encoding="utf-8")
    print(f"已落盘 {len(cards)} 张 → personas/；校验：{P.validate_all() or '✓'}")


if __name__ == "__main__":
    main()
