# -*- coding: utf-8 -*-
"""D-06 座位配置（v21.0）：人类固定 11 号；AI 座位锁定 7 席、可换 4 席（各配候补）。
轮换规则（已裁决）：每局恰好一个候补上场；每 4 局四个候补各上场一次（相位错开）。
评测模式（无人类）：11 号按候补 (清言, 小豆) 轮换——与 v20.1 config seat_plan 的 11 号池一致。
契约：
- seat_persona(seat, game_no, human_seat=HUMAN_SEAT) -> slug（"human" 表示人类座位）；座位越界抛 ValueError。
- all_slugs() -> 15 个 slug 集合；backup_seats() -> 可换座位 (候补, 相位)。
- config_entry(slug) -> config.PERSONAS 人设条目拷贝（卡未落盘时 state 兜底；档案键 name 与之逐字一致）。"""

HUMAN_SEAT = 11
LOCKED = {1: "doujie", 4: "xiaofeiyu", 6: "xiaog", 7: "dafeiyu", 8: "xiaoke", 10: "xiaochai", 12: "kejie"}
SWAPPABLE = {2: ("hajimi", "maimai"), 3: ("qianwen", "xiaoqi"), 5: ("xiaou", "wenxin"), 9: ("qingyan", "xiaodou")}
EVAL_SEAT11 = ("qingyan", "xiaodou")  # 评测模式（无人类）11 号候补池——与 v20.1 一致
_PHASE = {2: 0, 3: 1, 5: 2, 9: 3, 11: 3}
NAME_OF = {"doujie": "豆姐", "hajimi": "哈基米", "qianwen": "千问", "xiaofeiyu": "小肥鱼", "xiaou": "小欧", "xiaog": "小G娘", "dafeiyu": "大肥鱼", "xiaoke": "小克", "qingyan": "清言", "xiaochai": "小柴", "kejie": "克姐", "maimai": "麦麦", "xiaoqi": "小奇", "wenxin": "文心", "xiaodou": "小豆"}


def seat_persona(seat: int, game_no: int, human_seat: int | None = HUMAN_SEAT) -> str:
    """按座位与局号取人设 slug。输入：座位 1..12、局号（跨局档案 games_total）、人类座位（None＝评测模式）；
    输出：slug；座位越界抛 ValueError。human_seat 非 None 且等于座位 → "human"。"""
    if not (1 <= seat <= 12):
        raise ValueError(f"座位越界 {seat}")
    if human_seat is not None and seat == human_seat:
        return "human"
    if seat in LOCKED:
        return LOCKED[seat]
    primary, backup = SWAPPABLE.get(seat, EVAL_SEAT11)  # 11 号仅评测模式/非人类时可达
    return backup if (game_no + _PHASE[seat]) % 4 == 0 else primary


def all_slugs() -> set:
    """15 个 slug：锁定 7＋可换 4×2。"""
    return set(LOCKED.values()) | {s for pair in SWAPPABLE.values() for s in pair}


def backup_seats() -> dict:
    """可换座位的 (候补, 相位)——轮换测试与观察面板用。"""
    return {seat: (pair[1], _PHASE[seat]) for seat, pair in SWAPPABLE.items()}


def config_entry(slug: str) -> dict:
    """卡未落盘时的兜底：config.PERSONAS 人设条目拷贝（slug 不在表 → 空 dict）。"""
    import config
    name = NAME_OF.get(slug)
    return dict(next((p for p in config.PERSONAS["personas"] if p["name"] == name), {}))
