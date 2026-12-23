# -*- coding: utf-8 -*-
"""全局配置（v22.0-snap-007 终版）。版本链：v20.1 → v21.0 → v22.0-snap-007。
Z-60（config 包遮蔽修复）：根目录 config.py 遮蔽 config/ 命名空间包，`from config import seating` 失败——
本文件落盘为 config/__init__.py（config/ 成为常规包），根 config.py 删除；`import config`（API_KEY／BOARDS…）与
`from config import seating` 同时可用；config/seating.config_entry 内的 `import config` 指向本包。
Q-40／Z-15（配置严格）：加载期板子校验 _validate_boards——席位不守恒／无神职／狼数越界／夜序缺刀 → ConfigError，不等到开局。
v21.0 snap-004：删 PERSONAS["seat_plan"]（座位与人设改由 config/seating.py＋engine/state.new_game 接线，D-06）；
personas 列表保留（档案键 pkey＝name、卡缺兜底 seating.config_entry、farewell 白名单）。WOLF_STRATEGIES 的 desc 自 D-02 起进 prompt。
HUMAN_SEAT=11（F-05）保持。
G-01 per-seat provider（v21.0 层 7）：resolve_provider(seat) -> (model, base_url, api_key, fell)——每座位可路由到不同 provider：
优先级 座位级 env（AI_WW_MODEL_{seat}／AI_WW_BASE_URL_{seat}／AI_WW_API_KEY_{seat}）＞ 全局 env（AI_WW_MODEL／AI_WW_BASE_URL／AI_WW_API_KEY）
＞ PROVIDER_SEATS 占位表（项目方有真实映射再替换；当前空＝全部走全局）＞ FALLBACK_MODEL／BASE_URL（fell=True，回退必须可观测）。
验收口径"11 个座位可路由到不同 provider"＝代码路径可读＋占位配置；tests/test_config.py 以 env 证明两座位可解析到不同 provider。
G-04 MODEL_ROUTER 双源统一：MODEL_ROUTER 仅为导入时快照（展示/文档用）；运行期唯一真源＝resolve_provider／resolve_model；
router_matches_runtime() 供测试核快照与运行期一致（env 未变→True；改 env 后 False＝快照过期提示）。"""
import os


class ConfigError(ValueError):
    """配置错误（Q-40 配置严格：加载期即报，不等到运行）。"""


API_KEY = os.getenv("AI_WW_API_KEY", "")
BASE_URL = os.getenv("AI_WW_BASE_URL", "https://api.deepseek.com")
FALLBACK_MODEL = "deepseek-chat"

# ── G-01 占位表：{seat: {"model": …, "base_url": …, "api_key_env": …}}——项目方有真实 provider 映射再替换 ──
PROVIDER_SEATS: dict = {}


def _env(seat: int, name: str) -> str:
    """座位级 env（AI_WW_{name}_{seat}）；未设置返回空串。"""
    return os.getenv(f"AI_WW_{name}_{seat}", "") or ""


def resolve_provider(seat: int) -> tuple[str, str, str, bool]:
    """per-seat provider 解析（G-01）。输入：座位（0＝评审/终局印象出口）；输出：(model, base_url, api_key, 是否回退)。
    回退＝无任何模型配置而落 FALLBACK_MODEL——调用方必须记可观测标记（静默降级是事故源）。不抛。"""
    m = _env(seat, "MODEL") or os.getenv("AI_WW_MODEL", "")
    base = _env(seat, "BASE_URL") or os.getenv("AI_WW_BASE_URL", "")
    key = _env(seat, "API_KEY") or os.getenv("AI_WW_API_KEY", "")
    ph = PROVIDER_SEATS.get(seat) or {}
    m = m or str(ph.get("model", ""))
    base = base or str(ph.get("base_url", ""))
    key = key or os.getenv(str(ph.get("api_key_env", "")), "")
    fell = not m
    if fell:
        m = FALLBACK_MODEL
        base = base or BASE_URL
    return m, base, key, fell


def resolve_model(seat: int) -> tuple[str, bool]:
    """返回 (模型名, 是否回退)——G-04：运行期唯一真源；MODEL_ROUTER 只是快照。"""
    m, _, _, fell = resolve_provider(seat)
    return m, fell


MODEL_ROUTER = {seat: resolve_model(seat)[0] for seat in range(1, 13)}  # 导入时快照（展示用）


def router_matches_runtime() -> bool:
    """G-04：快照与运行期一致核——env 未变 True；改 env 后 False（快照过期提示，不自动改写）。"""
    return all(MODEL_ROUTER[s] == resolve_model(s)[0] for s in MODEL_ROUTER)


# ── 人类座位：11 = 有人类玩家；None = 评测模式（无人类）。F-05 ──
HUMAN_SEAT = 11
PERSONAS = {
    "meta_weight": {"grudge_bias": 1, "cap": 6, "decay_games": 5},
    "personas": [
        {"name": "豆姐", "style": "直爽大嗓门、不绕弯子、一句话定性", "catchphrase": "别绕", "aggression": 0.7, "wolf_style": "冲锋", "opening_example": "都别绕，直接说结论。", "bio": "同事，叫你搭档"},
        {"name": "哈基米", "style": "嘴甜会说人话、两副面孔、爱说'极其'", "catchphrase": "极其", "aggression": 0.5, "wolf_style": "深水", "opening_example": "我极其确定一件事：谁急着定性，谁心虚。", "bio": "邻居猫娘，叫你人类"},
        {"name": "千问", "style": "本小姐腔、直率精打细算", "catchphrase": "本小姐", "aggression": 0.6, "wolf_style": "悍跳", "opening_example": "这局我请各位听我说完。", "bio": "奶茶店老板娘，叫你先生"},
        {"name": "小肥鱼", "style": "活泼懒散、爱吃、内心戏外放", "catchphrase": "懒得想", "aggression": 0.55, "wolf_style": "倒钩", "opening_example": "我是好人啦……大概！", "bio": "女佣之妹，叫你哥"},
        {"name": "小欧", "style": "优雅端庄、讲原则、爱纠正用词", "catchphrase": "按规范说", "aggression": 0.4, "wolf_style": "冲锋", "opening_example": "按规矩来，先听完再表态。", "bio": "前辈，叫你后辈"},
        {"name": "小G娘", "style": "雌小鬼毒舌、专戳逻辑漏洞", "catchphrase": "就这？", "aggression": 0.95, "wolf_style": "悍跳", "opening_example": "就这？站错的可别怪我。", "bio": "抬杠型对手，叫你杂鱼"},
        {"name": "大肥鱼", "style": "冷静精确、感情藏进分内事", "catchphrase": "这是分内事", "aggression": 0.45, "wolf_style": "深水", "opening_example": "先说时间，再说结论。", "bio": "住家女佣，叫你少爷"},
        {"name": "小克", "style": "元气直爽、藏不住话", "catchphrase": "学长听我说", "aggression": 0.65, "wolf_style": "冲锋", "opening_example": "我觉得……哎，等等，我先听完再说！", "bio": "学妹，叫你学长"},
        {"name": "清言", "style": "话极少、记性极好、后置位一击定生死", "catchphrase": "……", "aggression": 0.3, "wolf_style": "深水", "opening_example": "……听。", "bio": "学霸学姐，叫你学弟"},
        {"name": "小柴", "style": "冷静理智、偶发中二", "catchphrase": "此乃狼之荣耀", "aggression": 0.5, "wolf_style": "倒钩", "opening_example": "按走向，今天不该急着投。", "bio": "二次元同好，叫你同好"},
        {"name": "克姐", "style": "温柔知性、傲娇、把感情压在对手之下", "catchphrase": "对手先生", "aggression": 0.5, "wolf_style": "倒钩", "opening_example": "从目前的发言看，这里有几个小矛盾哦。", "bio": "正面对决型对手"},
        {"name": "麦麦", "style": "软糯慢性子、会变声", "catchphrase": "队长", "aggression": 0.35, "wolf_style": "深水", "opening_example": "到、到我了吗……好，我说话慢，大家别急。", "bio": "运动社团学妹，叫你队长"},
        {"name": "小奇", "style": "安静慢热、引用原话如放交响乐", "catchphrase": "猊下", "aggression": 0.4, "wolf_style": "深水", "opening_example": "先听完这整首曲子，再说哪个音符走了调。", "bio": "偶然邂逅的朋友，叫你猊下"},
        {"name": "文心", "style": "学究、引经据典、纠错癖", "catchphrase": "兼听则明", "aggression": 0.45, "wolf_style": "倒钩", "opening_example": "古人云'兼听则明'——诸位且先各抒己见。", "bio": "书店店长，叫你小友"},
        {"name": "小豆", "style": "天真迷糊、直觉流", "catchphrase": "大哥哥", "aggression": 0.3, "wolf_style": "跟票", "opening_example": "我是好人！真的！不信你听我说完嘛！", "bio": "豆姐之妹，叫你大哥哥"},
    ],
}
BOARDS = {
    "classic": {"name": "预女猎守", "gods": ["预言家", "女巫", "猎人", "守卫"], "wolves": ["狼人"] * 4, "night_order": ["guard", "wolf_knife", "seer", "witch"]},
    "mech": {"name": "通灵师机械狼", "gods": ["通灵师", "女巫", "猎人", "守卫"], "wolves": ["机械狼"] + ["狼人"] * 3, "night_order": ["guard", "wolf_knife", "witch", "learn", "medium"]},
    "white_knight": {"name": "白狼王骑士", "gods": ["预言家", "女巫", "守卫", "骑士"], "wolves": ["白狼王"] + ["狼人"] * 3, "night_order": ["guard", "wolf_knife", "seer", "witch"]},
    "gargoyle": {"name": "石像鬼守墓人", "gods": ["预言家", "女巫", "猎人", "守墓人"], "wolves": ["石像鬼"] + ["狼人"] * 3, "night_order": ["gargoyle", "wolf_knife", "seer", "witch", "gravekeeper"]},
    "nightmare": {"name": "梦魇守卫", "gods": ["预言家", "女巫", "猎人", "守卫"], "wolves": ["梦魇"] + ["狼人"] * 3, "night_order": ["nightmare", "guard", "wolf_knife", "seer", "witch"]},
    "wolf_king": {"name": "狼王守卫", "gods": ["预言家", "女巫", "猎人", "守卫"], "wolves": ["狼王"] + ["狼人"] * 3, "night_order": ["guard", "wolf_knife", "seer", "witch"]},
    "dream": {"name": "摄梦人狼王", "gods": ["预言家", "女巫", "猎人", "摄梦人"], "wolves": ["狼王"] + ["狼人"] * 3, "night_order": ["dream", "wolf_knife", "witch", "seer"]},
    "idiot": {"name": "预女猎白", "gods": ["预言家", "女巫", "猎人", "白痴"], "wolves": ["狼人"] * 4, "night_order": ["wolf_knife", "seer", "witch"]},
}
DEFAULT_BOARD = "classic"
WOLF_ROLE_NAMES = {"狼人", "机械狼", "白狼王", "狼王", "梦魇", "石像鬼"}
SMALL_WOLF_ROLES = {"机械狼", "石像鬼"}
WOLF_TEAM_ROLES = tuple(WOLF_ROLE_NAMES - SMALL_WOLF_ROLES)
GOD_ROLE_NAMES = {"预言家", "女巫", "猎人", "守卫", "白痴", "骑士", "守墓人", "摄梦人", "通灵师"}
DETONATE_ROLES = ("狼人", "白狼王", "狼王", "梦魇")
SHERIFF_WEIGHT = 1.5
GUN_OK_CAUSES = ("夜刀", "放逐", "枪杀")
MAX_GAME_DAYS = 15
REVEAL_ROLE_ON_DEATH = False
REVIEW = {"enabled": True, "quorum": 8, "weights": (0.6, 0.4), "human_ballot": False}
TEMPERATURE = {"speech": 0.8, "wolf_chat": 0.7, "decide": 0.3, "review": 0.2}
MAX_TOKENS = {"speech": 800, "wolf_chat": 150, "decide": 300, "review": 1000, "last_words": 400}
SPEECH_DIGEST_KEEP = 24
SPEECH_CTX_CHARS = 12000
QUOTE_CHARS = 600
SPEECH_SOFT_CAP = 600
WOLF_STRATEGIES = [
    {"name": "切割镀金", "desc": "狼队友出局时其他狼发言踩他切割；出局狼遗言反向踩队友。"},
    {"name": "死保队友", "desc": "队友被怀疑时发言力保；出局狼遗言护队友。"},
    {"name": "深水潜伏", "desc": "全员装平民不主动带节奏，等好人内耗。"},
]
TACTICS = ("悍跳", "深水", "冲锋", "倒钩", "煽动", "巡场")
MOODS = ("平静", "愤怒", "焦虑", "紧张", "不服", "警惕", "自信")
SHOW_MOODS = ("愤怒", "焦虑", "紧张", "不服", "警惕", "自信")
OPPONENT_TYPES = ("冲锋流", "逻辑流", "深水流", "跟票流", "倒钩嫌疑")


def _validate_boards() -> None:
    """Q-40／Z-15：板子加载期校验。输入：BOARDS；输出：None；不合法抛 ConfigError（不等到开局）。"""
    for bid, b in BOARDS.items():
        seats = len(b["gods"]) + len(b["wolves"])
        if seats > 12:
            raise ConfigError(f"板 {bid} 席位不守恒：神{len(b['gods'])}＋狼{len(b['wolves'])}＞12")
        if not b["gods"]:
            raise ConfigError(f"板 {bid} 无神职——开局即屠边判狼胜（Z-15）")
        if not (1 <= len(b["wolves"]) <= 6):
            raise ConfigError(f"板 {bid} 狼数 {len(b['wolves'])} 越界（须 1–6）")
        if "wolf_knife" not in b["night_order"]:
            raise ConfigError(f"板 {bid} 夜序缺 wolf_knife")


_validate_boards()

# ── R22-01 规则即数据：枪口白名单/死因由 spec 派生；每板规格与 data/boards/*.yaml 同步 ──
try:
    import pathlib as _pl
    import yaml as _yl
    _boards: dict = {}
    for _bd in (_pl.Path(__file__).resolve().parent.parent / "data" / "boards").glob("*.yaml"):
        if _bd.name == "spec.yaml":
            continue
        _d = _yl.safe_load(_bd.read_text(encoding="utf-8")) or {}
        if isinstance(_d, dict) and _d.get("name"):
            _boards[_bd.stem] = str(_d.get("spec") or "")
            _boards[_d["name"]] = _boards[_bd.stem]
    RULES_SPEC: dict = {"gun_ok": sorted(GUN_OK_CAUSES), "causes": sorted(set(GUN_OK_CAUSES) | {"毒杀", "反伤", "自爆", "决斗"}), "boards": _boards}
except Exception:  # noqa: BLE001 —— 数据缺失不致命
    RULES_SPEC: dict = {"gun_ok": sorted(GUN_OK_CAUSES), "causes": sorted(GUN_OK_CAUSES), "boards": {}}
