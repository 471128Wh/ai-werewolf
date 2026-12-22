# ASSETS · 回填清单（v21.0 snap-004 重勾；勾选口径：代码在档且能指到文件/函数）

## 提示词资产
- [x] prompts/core.md（v18.0 交付，v21.0 未动）
- [ ] prompts/frameworks/（历史 9 框架约 2.5 万字——按板拼接方案待批）
- [ ] prompts/roles/（16 角色专属打法块）
- [x] engine/focus.py（报验-票型矛盾/改票/对跳/平安夜/过度保护）
- [x] personas/*.yaml ×15＋schema.json＋relationships.yaml（D-06；三处文本修正已写入；tools/import_personas.py）
- [x] agents/persona.py few_shot（12 人设开场白，仅风格参考）＋data/speech_examples.yaml

## 规则机制
- [x] fact_check/claims 正则版（recall）＋ belief_deltas 消费＋记忆闭环渲染
- [x] 警徽移交/撕徽（engine/badge.py）；[x] 警徽流目标推导（engine/badgeflow.py，D-07）；[x] 警徽流口信——已否决（不做，资产关闭）
- [x] 抑制白名单 GUN_OK_CAUSES＋双刀视同狼刀
- [x] 第四条硬约束（胜负先于技能，settle 链内 check_win）
- [x] 发言顺序（day._speech_order：警长选向/死者锚点；模数＝玩家数）
- [x] 猎人枪时点（天亮结算，R3；「死亡原因归档」G-8 注）
- [x] night_order 每板独立（8 板；裁决 2 板 6 例外）
- [x] 机械狼学习闭环（守护/毒/双刀/查验 N-5/学枪）＋学习查验结果渲染（B-7，private 注册表）
- [x] 守墓人 v2.4 夜间验尸（_gravekeeper_action，T-1~T-7；feared 死分支已删）
- [x] 双爆两日流程（A-01·G-7：election_state 状态机，六场景测试；B-91 守卫）
- [x] 女巫被恐惧仍知刀口（C-02·读法 A；prompts 渲染"刀口告知"）
- [x] 白狼王不可带走自己（G-3，结算闸带金丝雀）；天亮枪伤免疫（N-7）
- [x] 座位号解析统一出口（C-01 engine/parse.py；F-12 闭合；B-3 动词优先）
- [x] 强制行动重问一次（C-03）；解析失败计 invalid_targets（E-01#3）
- [x] 退水者投票权两段式（F-01·G-9 读法 B）
- [x] 竞选 PK 时序（PK-1：PK 发言先于 PK 投票）
- [x] 狼队夜聊多轮（C-01：≥3 轮自由对话＋刀口依据）
- [x] 三段式发言骨架与禁忌校验（D-05：engine/speech_rules.py＋data/speech_rules.yaml）；法官台词脚本化（data/judge_lines.yaml）

## 角色与板子
- [x] 特殊角色 16 全
- [x] 8 板配置（封板 v2.4 对齐）
- [x] 自爆＋双爆（两日流程）
- [x] 人设卡完整字段（15 张 YAML 常驻＋行为层 ≤1200 字/人）
- [x] 九维硬指标补全（E-01：9/9 真算；四维纯函数＋金丝雀 2 条）
- [x] test_test_quality 测试质检 linter（AST 恒真检测）

## 工程资产
- [x] agents/llm.py 多 provider＋重试退避＋health_check＋token 计量（G-02）＋回退标记（C-08）＋per-seat provider 路由（G-01）
- [x] ports 依赖倒置＋评审通道注入（C-06）＋sink（A-06）＋install(decisions)（X-09）；per-seat 路由；decision_log
- [x] audit_keys 四查；mutation_check 44 条金丝雀（E-04 先全量绿再逐突变）；smoke 无 Key 冒烟
- [x] 结构化日志与决策快照（engine/glog.py，G-03）；JSON schema（engine/schema.py，A-05）；私密信息注册表（engine/private.py，A-04）
- [x] 数据库与画像（engine/database.py，E-02）；学习闭环（engine/learning.py，E-03）
- [x] Player.get 白名单
- [x] record_game 幂等＋防重放（B-02）；settle_chain 幂等（C-07）
- [x] .gitignore＋CI 四关文本（55 键／44 条；v22 建仓库启用）
- [x] pyproject.toml（ruff/mypy/coverage/radon/vulture 配置段）＋vulture 白名单（G-02，未实跑）
- [x] 人类座位 11 号（F-05）＋座位配置（config/seating.py，D-06）

## 体验层
- [x] 人类私密信息面板（B-01①：web /private——查验/信念/刀口随时可看）
- [x] 观察面板上帝视角（B-01②：web /observe——全部 AI 会话原文/决策依据/状态快照/夜聊全文；默认全开、只读、不进 prompt）
- [x] 发言完整显示去 60 字截断（B-02：day/night/comm/web）
- [x] 人类知情狼可见黑板摘要（D-08，对局中实时；C-01 扩展为夜聊全文）
- [x] 复盘回读通道（GameArchive.snapshots/events 入档，观察页可回看——B-01③）

## 已回填确认
[x] EXP-1 预算制全文上下文（24/12000/600＋降级）；[x] 接口契约文档（ARCHITECTURE v21.0 §1–§19）
