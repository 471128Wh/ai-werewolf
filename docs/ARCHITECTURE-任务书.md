# ARCHITECTURE — 接口契约速查（v17.2 / 2026-12-19）
> 依据：config.py + engine/types.py 批次 1 原文。
> 任何窗口改代码前先读此页；与代码冲突时以代码为准，并回来更新本页。

## 1. 状态访问双轨制（P0 事故最高发区，必读）
**dataclass 字段（用 g.x / p.x，禁止 g["x"]）**：
- Game：players, board_id, winner, votes, deaths, beliefs, belief_reasons,
  personas, _state, _index
- Player：id, role, human, name, alive, flags（有 .get() 垫片；
  无 __getitem__，p["id"] 必崩——P0-1 的病根）

**状态键（用 g["x"]，禁止 g.x）—— STATE_KEYS 全集 23 个**：
- 核心：day, phase, board, first_night_done
- 发言：speeches
- 狼队：wolf_channel, wolf_tactic_log, _wolf_knife_prefs
- 记忆：emotions, opponent_reads
- 夜间结算：night_log, pending_deaths, guard_target, guard_blocked,
  witch_used, hunter_gun
- 警徽/白天：sheriff, sheriff_flow, votes_today, dead_today, knight_duel
- 复盘：review, eval_meta

易混三对（按命名推断语义，以代码为准）：
votes(字段,历史票) ≠ votes_today(状态键,当日票)
deaths(字段,死亡记录) ≠ dead_today(状态键)
board(状态键) ≠ board_id(字段)

## 2. 角色集合（config.py）
WOLF_ROLE_NAMES = {"狼人", "机械狼"}      # 全部狼队身份
SMALL_WOLF_ROLES = {"机械狼"}             # ⚠️ 命名地雷：=互不知晓者（机械狼），
                                          #    与旧术语"小狼=普通狼"相反
【批次 C 落地】INFORMED_WOLF_ROLES = WOLF_ROLE_NAMES - SMALL_WOLF_ROLES
（知情狼：可看黑板 / 不可被刀 / 会为队友反应）
扩展规则：新狼角色（白狼王/狼王/梦魇/石像鬼）进 WOLF_ROLE_NAMES、
不进 SMALL_WOLF_ROLES，即自动获得知情权，三处判断零改动。

## 3. 关键配置值
- MODEL_ROUTER：12 席当前同一模型（单一环境变量 AI_WW_MODEL）；
  per-seat 差异化待批次 D 加 AI_WW_MODEL_{seat} 覆盖（见 A-1）
- PERSONAS：meta_weight(grudge_bias=1, cap=6, decay_games=5) 与 1~12 席
  人设混装——遍历人设必须过滤非整数键（见 A-3）
- BOARDS：classic（4狼+预女守猎+4民）/ mech（3狼+机械狼+预女守猎+4民）
  ⚠️ mech ≠ 封板板7（封板为通灵师机械狼）；批次 E 对齐（见 A-2）
- REVIEW：quorum=8, weights=(0.6硬指标, 0.4同行评审), human_ballot=False
- HUMAN_SEAT=1（人类坐 1 号位，该座"豆姐"人设在人类局不生效）
- TEMPERATURE/MAX_TOKENS：speech 0.8/300，wolf_chat 0.7/120，
  decide 0.3/200，review 0.2/800

## 4. 严格层行为
- Player/Game 均有 __setattr__ 白名单（_VALID），动态属性直接 AttributeError
- g["x"] 五种 dict 方法全部先查 STATE_KEYS；Game.get() 未知键抛 KeyError
- by_id(g, pid) 找不到抛 KeyError，绝不静默返回 None
- to_dict() 导出时排除 state["review"]

## 5. 死因字符串（写抑制白名单前必查）
已确认存在："毒杀"。刀杀/放逐/枪杀的确切字符串以 night.py / day.py 写入
deaths[].cause 的实际值为准——R-NEW-2 落地前先 grep 确认，禁止凭猜测写白名单。

## 6. 已知配置级问题（A 系列）
- A-1 per-seat 模型路由无差异化入口（12 席同一环境变量）→ 批次 D
- A-2 mech 板 ≠ 封板板7（预言家 vs 通灵师）→ 批次 E 对齐
- A-3 PERSONAS 混装 meta_weight 字符串键 → 批次 2 审阅必查
- A-4 SMALL_WOLF_ROLES 命名地雷 → 批次 C 用 INFORMED_WOLF_ROLES 替代
- A-5 STATE_KEYS 已含警徽/骑士/女巫/守卫键位 → 批次 C 无需新增状态键
