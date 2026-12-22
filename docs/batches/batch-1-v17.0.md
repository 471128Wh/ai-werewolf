收到。先交代两件必须说清的事，然后直接开始发代码。
关于“完整代码”的实话
体量：完整项目约 40 个文件、7000 行左右，一条消息装不下，只能分批交付（约 6 批）
能逐字恢复的部分：v16 验证体系（mutation_check.py、test_test_quality.py）、v17 全部新模块、P2 补丁——这些我有原文，原样给你
只能重建的部分：engine/agents/prompts/web 的 v16.1 原文，历史记录只能调取片段（检索功能覆盖不全）。这部分我按审计报告引用的接口 + v16.0 交付记录 + 全部设计文档重建，保证结构一致、可运行；个别细节（板子规则、提示词措辞）属于重建版，我会在文件头标注
兜底：验证体系是原版的——安装日跑 audit + pytest + 变异金丝雀，重建部分的任何不自洽都会被揪出来
如果你更想要“在你 v6 文件基础上升级”的路线，把 v6 文件夹的文件发我，我随时改走那条路。现在先按重建版交付。
交付批次表
批	内容	状态	
已交付	v17 复盘评分系统 4 文件、P2 补丁、mutation_check、test_test_quality	✅ 前几条消息	
1（本条）	项目清单 + config.py + engine/types.py	👇	
2	engine/state.py（开局/轮换）+ engine/meta.py（跨局记忆）	待发	
3	emotion.py / memory.py / night.py / day.py	待发	
4	agents/decisions.py + agents/prompts.py	待发	
5	scripts/audit_keys.py + eval.py + web/app.py	待发	
6	测试全套 + prompts/core.md + README	待发	
批次 1
项目结构（照此存放）
D:\AI狼人杀\
├─ config.py                  ← 本批
├─ engine\
│  ├─ __init__.py             ← 空文件即可
│  ├─ types.py                ← 本批
│  ├─ state.py / meta.py      ← 批次2
│  ├─ emotion.py / memory.py / night.py / day.py  ← 批次3
│  ├─ scoring.py / aggregate.py / review.py       ← 已交付
├─ agents\
│  ├─ __init__.py             ← 空文件
│  ├─ decisions.py / prompts.py ← 批次4
│  └─ reviewer.py             ← 已交付
├─ scripts\
│  ├─ __init__.py             ← 空文件
│  ├─ audit_keys.py / eval.py / postgame.py ← 批次5
│  └─ mutation_check.py       ← 已交付
├─ web\app.py                 ← 批次5
├─ prompts\core.md            ← 批次6
├─ tests\                     ← 批次6 + 已交付的两个测试文件
└─ README.md                  ← 批次6
config.py（完整）
# -*- coding: utf-8 -*-
"""全局配置（v17 重建版）：模型路由、人设、板子、记忆权重、复盘参数。"""
import os
# ── 模型路由：每座位可不同，回退时显式警告 ──
API_KEY = os.getenv("AI_WW_API_KEY", "")
BASE_URL = os.getenv("AI_WW_BASE_URL", "https://api.deepseek.com")
MODEL_ROUTER = {seat: os.getenv("AI_WW_MODEL", "deepseek-chat") for seat in range(1, 13)}
FALLBACK_MODEL = "deepseek-chat"
def resolve_model(seat: int) -> tuple[str, bool]:
    """返回 (模型名, 是否回退)。回退必须让调用方打警告——静默降级是事故源。"""
    m = MODEL_ROUTER.get(seat)
    if m:
        return m, False
    return FALLBACK_MODEL, True
# ── 人类座位：1 = 有人类玩家；None = 评测模式（无人类）──
HUMAN_SEAT = 1
# ── 人设：座位 1/12 固定，2~11 每局轮换 ──
# 结构说明：meta_weight 是全局记忆权重（不是某个人的），与座位人设同表存放
PERSONAS = {
    "meta_weight": {                 # v16.1 竞技护栏
        "grudge_bias": 1,            # 旧怨偏置；设 0 = 恩怨完全不进信念
        "cap": 6,                    # 信念分封顶（5+bias 与 6 取小）
        "decay_games": 5,            # 超过 5 局的旧怨不再产生偏置
    },
    1:  {"name": "豆姐", "style": "直率大姐，重票型，发言冲但讲道理"},
    2:  {"name": "老K", "style": "沉稳老练，擅长归票带队，话不多但准"},
    3:  {"name": "小狐狸", "style": "灵动狡黠，表水能力强，擅长伪装"},
    4:  {"name": "铁面", "style": "冷面推理，只认证据，不认人情"},
    5:  {"name": "话痨", "style": "高输出发言，节奏快，喜欢铺逻辑"},
    6:  {"name": "隐者", "style": "话少但精准，深水型，关键轮才发力"},
    7:  {"name": "学者", "style": "引经据典，逻辑链长，偶尔啰嗦"},
    8:  {"name": "莽夫", "style": "情绪化冲锋，容易被带节奏，也敢打敢冲"},
    9:  {"name": "温姐", "style": "温和斡旋，擅长站边与安抚"},
    10: {"name": "猎手", "style": "敏锐抓漏洞，攻击性强，咄咄逼人"},
    11: {"name": "影子", "style": "低调跟随，存在感低，投票稳健"},
    12: {"name": "克姐", "style": "冷静克制，反逻辑高手，不轻易站边"},
}
# ── 板子 ──
BOARDS = {
    # 12 人标准局：4 狼 4 神 4 民
    "classic": ["狼人"] * 4 + ["预言家", "女巫", "守卫", "猎人"] + ["平民"] * 4,
    # 机械狼局：3 普通 + 1 机械狼（互不知晓）
    "mech": ["狼人"] * 3 + ["机械狼"] + ["预言家", "女巫", "守卫", "猎人"] + ["平民"] * 4,
}
DEFAULT_BOARD = "classic"
WOLF_ROLE_NAMES = {"狼人", "机械狼"}
SMALL_WOLF_ROLES = {"机械狼"}        # 死亡结算走特殊分支（情绪泄露防护）
# ── 复盘评分（同行评审制）──
REVIEW = {
    "enabled": True,
    "quorum": 8,                     # 12 席至少 8 张有效票
    "weights": (0.6, 0.4),           # 硬指标 : 同行评审
    "human_ballot": False,           # 人类默认不投票，但可被评选
}
# ── LLM 调用参数 ──
TEMPERATURE = {"speech": 0.8, "wolf_chat": 0.7, "decide": 0.3, "review": 0.2}
MAX_TOKENS = {"speech": 300, "wolf_chat": 120, "decide": 200, "review": 800}
engine/types.py（完整）
# -*- coding: utf-8 -*-
"""严格状态层（v17 重建版）。
三层严格：① slots 禁动态属性 ② __setattr__ 字段白名单（全 Python 版本一致）
③ 状态键白名单（g["..."] 只允许 STATE_KEYS，静态审计与运行时双重校验）。
文件头标注：本文件为依据 v16 接口记录的重建版。"""
from __future__ import annotations
from dataclasses import dataclass, field
# ───────────────────────── Player ─────────────────────────
@dataclass(slots=True)
class Player:
    id: int
    role: str = "平民"
    human: bool = False
    name: str = ""
    alive: bool = True
    flags: dict = field(default_factory=dict)    # 技能状态：药/守/枪/决斗
    def get(self, key, default=None):
        """dict 兼容 shim（历史代码用 p.get('name')）；未知属性返回 default。"""
        return getattr(self, key, default)
Player._VALID = {"id", "role", "human", "name", "alive", "flags"}
def _make_strict(cls):
    def __setattr__(self, key, value):
        if key not in cls._VALID:
            raise AttributeError(
                f"{cls.__name__} 没有字段 {key!r}——严格层（全 Python 版本）")
        object.__setattr__(self, key, value)
    cls.__setattr__ = __setattr__
    return cls
_make_strict(Player)
# ───────────────────────── Game ─────────────────────────
STATE_KEYS = {
    "day", "phase", "speeches", "wolf_channel", "emotions", "opponent_reads",
    "wolf_tactic_log", "_wolf_knife_prefs", "night_log", "sheriff", "sheriff_flow",
    "votes_today", "dead_today", "pending_deaths", "guard_target", "witch_used",
    "hunter_gun", "knight_duel", "board", "first_night_done", "review",
    "eval_meta", "guard_blocked",
}
@dataclass(slots=True)
class Game:
    players: list = field(default_factory=list)
    board_id: str = "classic"
    winner: str | None = None
    votes: list = field(default_factory=list)           # [{day,kind,ballots,tally}]
    deaths: list = field(default_factory=list)          # [{day,pid,cause,role,actor}]
    beliefs: dict = field(default_factory=dict)         # {holder_id:{target_id:分}}
    belief_reasons: dict = field(default_factory=dict)  # {holder_id:{target_id:理由}}
    personas: dict = field(default_factory=dict)        # {pid: 人设dict}
    _state: dict = field(default_factory=dict)          # 白名单状态槽
    _index: dict = field(default_factory=dict)          # pid→Player 缓存
    # ── dict 访问层：状态键白名单 ──
    def __getitem__(self, key):
        if key not in STATE_KEYS:
            raise KeyError(f"Game 没有状态键 {key!r}——严格层（补进 STATE_KEYS 或改用属性）")
        return self._state.get(key)
    def __setitem__(self, key, value):
        if key not in STATE_KEYS:
            raise KeyError(f"Game 没有状态键 {key!r}——严格层（补进 STATE_KEYS 或改用属性）")
        self._state[key] = value
    def get(self, key, default=None):
        if key not in STATE_KEYS:
            raise KeyError(f"Game 没有状态键 {key!r}——严格层")
        return self._state.get(key, default)
    def setdefault(self, key, default=None):
        if key not in STATE_KEYS:
            raise KeyError(f"Game 没有状态键 {key!r}——严格层")
        return self._state.setdefault(key, default)
    def pop(self, key, *default):
        if key not in STATE_KEYS:
            raise KeyError(f"Game 没有状态键 {key!r}——严格层")
        return self._state.pop(key, *default)
    def __delitem__(self, key):
        if key not in STATE_KEYS:
            raise KeyError(f"Game 没有状态键 {key!r}——严格层")
        del self._state[key]
    # ── 导出（复盘/存档用）──
    def to_dict(self) -> dict:
        return {
            "board_id": self.board_id,
            "winner": self.winner,
            "votes": self.votes,
            "deaths": self.deaths,
            "beliefs": self.beliefs,
            "belief_reasons": self.belief_reasons,
            # v16 P3-4 原样：复盘可对上"这局豆姐是几号"
            "personas_map": {str(pid): (per or {}).get("name", "")
                             for pid, per in self.personas.items()},
            "players": [{"id": p.id, "role": p.role, "human": p.human,
                         "name": p.name, "alive": p.alive, "flags": p.flags}
                        for p in self.players],
            "state": {k: v for k, v in self._state.items() if k != "review"},
        }
Game._VALID = {"players", "board_id", "winner", "votes", "deaths", "beliefs",
               "belief_reasons", "personas", "_state", "_index"}
_make_strict(Game)
# ───────────────────────── 工具 ─────────────────────────
def by_id(g: Game, pid: int) -> Player:
    """按座位号取 Player；找不到立即报错，绝不静默返回 None。"""
    p = g._index.get(pid)
    if p is None:
        for q in g.players:
            if q.id == pid:
                g._index[pid] = q
                return q
        raise KeyError(f"没有 {pid} 号玩家")
    return p
def is_ai(g: Game, pid: int) -> bool:
    return not by_id(g, pid).human
存放与自检
按上面的结构建文件夹，把两个文件存进去（__init__.py 建空文件即可）
快速自检（在 D:\AI狼人杀 目录运行）：
python -c "import config; print(config.PERSONAS['meta_weight']); print(len(config.BOARDS['classic']))"
期望输出：{'grudge_bias': 1, 'cap': 6, 'decay_games': 5} 和 12。
批次 1 完成。回复“继续”，我发批次 2（state.py 开局与人设轮换 + meta.py 跨局记忆，这两个文件承载恩怨/画像/衰减的全部逻辑）。