# CHANGELOG

## v19.0 EXP-1（2026-12-19）
发言上下文长度护栏：render_speech_row 全文渲染＋speech_digest 预算制＋quote_player config 化。

## v19.0-P1（2026-12-19）
预算补丁：12→24 / 3000→12000（降级由 monkeypatch(500) 测试覆盖）。

## v19.0 大改 批1/批2/批3（2026-12-20）
规则引擎层 18 文件／agents 4 文件（多 provider、预算制 prompts、生成即记忆）／验证层收尾（audit 四查、mutation 金丝雀、smoke、tests 18 文件、README/core.md）。

## v20.0（2026-12-20）
- 零勘误：E1–E10 全部写入文件（STATE_KEYS 53 键/机械狼学习守护与毒/狼队计划接线/wolf_strategy 等）
- N-1~N-9、G-1~G-6、C-1~C-6 落地；守墓人 v2.3 重写；补交 test_boundary/test_gravekeeper/test_test_quality、Player.get 白名单
- 批1 回退项修复：aggregate 恢复 lvp_note；review voter_accuracy 分母按非空奖项；render_report 渲染 lvp_note
- 文档债清偿：ARCHITECTURE/ASSETS/本 CHANGELOG

## v20.0-审阅（2026-12-20）
不能过（返工后可过）：31 项全落地；首跑必红 ≥4（计数链 38≠42／幂等丢失／holder 断言／digest 断言）＋空断言 2；独立发现 13 条；体验 24→29 接受；裁决 8/Q-1/Q-3/R1-15 返工单已发；四关首跑仍未发生。

## v20.1（2026-12-20，返工批 v1.2·44 项）
- A-01 双爆两日流程（G-7·裁决 8）：election_state 状态机（pending/interrupted/cancelled/done）；第一爆中断竞选＋保存上警信息＋结束白天＋警徽不流失；Day2 竞选继续；第二爆取消竞选＋吞警徽；两爆不同天；detonations_today→detonations_total 局级；六场景测试
- A-02 删 feared 死分支（守墓人/石像鬼/摄梦人/通灵师/机械狼——G-10/Q-1/裁决 6）；A-03「死亡原因归档」注（G-8）
- B-01 金丝雀计数 38→42（五处文档同步）；B-02 record_game 幂等＋防重放（meta_recorded/局指纹/recent_fps）；B-03 holder 断言查仇人轴；B-04 digest 降级断言；B-05/B-06 空断言修复（test_farewell/test_state）；B-07 linter 升 AST 恒真检测
- C-01 engine/parse.py parse_seat 统一解析（8 处）；C-02 女巫被恐惧仍知刀口（刀口告知）；C-03 强制行动重问一次；C-04 同意票带目标计入提案；C-05 人类投票者不入恩怨；C-06 评审通道 ports 注入（engine 零反向 import）；C-07 settle_chain 幂等；C-08 ask_messages meta 回退标记
- D-01/D-02 情绪接线（on_speech_attacks/on_vote_result）；D-03 eval farewell_notes；D-04 web absorb；D-05 人类投票理由 human_speech 重问；D-06 QUOTE_CHARS 600 对齐；D-08 人类知情狼黑板摘要
- E-01 Borda 断言；E-02 C/D/F/V 新增用例；E-03 G-3 结算闸锚点（mutation_check 整文件闭合 §29）；E-04 先全量绿再逐突变、去 -x、分母 42
- F-01 删死键 votes_today/dead_today/hunter_gun（53 键守恒）；F-02 smalls→informed_wolves；F-03 守墓条目渲染；F-04 HANDOFF 状态（闭合条）；F-05 人类座位 1→11
- G-01 .gitignore＋CI 四关文本（v21 建仓库启用，首个基线提交＝v20.1 快照）；G-02 token 计量（eval_meta["token_usage"]）
- H-01 封板 v2.4 全文已收（本批用 v2.4；v2.5 草案在批期间起草，v21 前定稿）；H-02 梦魇阻断范围注（G-10 文字随 v2.5 发布，本批仅代码/注释引用）；H-03 v2.5 时点确认
- V-01 memory g["beliefs"]→g.beliefs（必崩修复）；V-02 on_speech_attacks 边界 1..12＋by_id；V-03 UI 私密日志门控（免疫/反伤/恐惧仅归属者为人类可见；梦魇目标告知）
- N-9 金丝雀锚点迁移（election_state=="pending" 行）；meta 恩怨方向锚点随 C-05 同步
- 新增文件：engine/parse.py、tests/test_parse.py、.gitignore、.github/workflows/ci.yml
- 测试同步：test_double_detonation_v4 重写为两天两爆；test_review 传 ballot 参数；test_types none_ok 更新；决斗用例改 raw 覆盖；白痴无票用例票格式修正；屠边用例确定性构造
- 四关：纯迭代未运行（项目方口径：不跑）——静态推演＋未运行声明；v21 首跑为准

## v21.0（2026-12-21，对齐返工收口批·快照 v21.0-snap-003）
- 阶段 0 清障（P 组）：P-01 recall 括号（B-1，import 链恢复）；P-02 否定统一 helper＋B-68 句中否定（parse is_negated/negates/parse_seat）；P-03 带走正则 带(?:走)?X号（B-36）；P-04 smoke 走到投票断言（B-25）；P-05 评审两参适配器＋render_report ok:False 先打 reason（X-21-1/2）；P-06 settle 免疫日志 .human 门控（B-37）；P-07/P-08 项目方核
- 结构地基：A-01 金丝雀单源化（删硬编码 42；README↔len(MUTATIONS) 双向核＋锚点可解析测试）；A-02 Death/Vote 数据类（engine/records.py；涟漪三处 dict 化：types.to_dict／scoring.archive_view／postgame --save；build_ballot_prompt 的 dumps 进 ask_ballot try）；A-03 53 键七域拆分（domain_of 反查）；A-07 _wolf_round 拆三函数（_collect_wolf_stances/_aggregate_knife/_render_blackboard）
- 收口批（三-A，11 项）：1d-01 适配器／1d-02 A-02 涟漪／1d-03 smoke／1d-04 女巫 feared 分支（B-75：基线比对＝v20.1 1c 基线缺陷，非 1d② 漂移；_witch_action 拆四函数，日志门控，学习毒块外置）／1d-05 B-62 _agrees＋B-63 救药 helper＋不毒守卫核验／1d-06 B-67 事实核查 kind 过滤／1d-07 B-68 否定词表统一＋B-71 注解／1d-08 B-64 模数、B-74 恢复日不重复发言、B-76 全员上警直接终结、B-65 AI 解析失败计违规、B-77 注解、Q-02 _sheriff_election/_vote_round 拆分／1d-09 B-58 落选不服／1d-10 文档（B-73 口径：代码 58、tests 23）／1d-11 测试（nightmare 三参 lambda 重做 B-52）
- 快照链：snap-001 起点 → snap-002 作废 → snap-003 首个完整可落盘的树
- 已知口径：B-68 '不是，我自爆' 判否定（假阴性接受）；全员上警直接终结无 PK 发言；有投票且唯一当选后当选者仍走一次 PK 发言环（基线原样）
- 文档残留：web/app.py 标题串 v20.1；ASSETS v21.0 重勾随 A 组
- 四关：纯迭代未运行——四关首跑移 v22+

## v21.0-snap-003 阶段0审计（2026-12-21，审阅 AI 静态审计·定稿）
- 闸门：**有条件放行**——硬条件三项：B-91 一行守卫（day._sheriff_election 缺 if not resume——"注释≠代码"现行案例）、两条基线带病测试修正（test_digest_window_24 "第5条"→"第6条"／test_self_vote_allowed dims 补齐——测试自身写错，不改代码）、b73 计数口径与 MANIFEST 落盘对齐（口径 A：skip 集排除交接文档）
- 三-A 11 项：9 已修、2 部分修（1d-07 漏 B-71 参数注解；1d-08 漏 B-74 守卫＋B-77 参数注解）；P 组 8 项全落地（P-03 已修·缺测）；A 组 4 项全已修；声明失实本轮 5 处（B-87 注解／3·6 推演／6·6 推演／day.py docstring 的 B-74 声称／test_review"基线静态全过"）
- 体验 29/40 不变（狼队协同填表感注记在；边缘规则双爆注记解除）；代码质量 23/30
- 独立新发现 10 条：B-73 与 MANIFEST 互斥／smoke 防烂局死码（S-01）／parse_seat 首数字遗留（B-3）／vote_intent 布尔漏入（X-05）／竞选 PK 结构双生缺陷（PK-1）／人类竞选输入校验不对称／least_recent 轮换失效／farewell 硬编码（B-27）／eval n=0·postgame 无 key（B-28/31）／test_v02 或断言偏弱（B-32）
- 四关预测：audit 绿；pytest 红 3–5（b74／window_24／self_vote 必红＋b73 条件＋v02 待定）；mutation 被 E-04 守卫拦截；smoke 绿
- v21.1 立项建议 13 项（X-01/X-02/策略 desc/学习验渲染/PK 时序/X-03/X-05·X-06/parse_seat 动词入口/vote_intent 布尔/人类输入对称化/appearances/B-27·28·31/MODEL_ROUTER 双源）——**全部并入 snap-004 一次交付，见下段**
- 报告原文归档：docs/reviews/v21.0-snap-003-阶段0审计报告.md（snap-004 全量包 14/15 发）

## v21.0-snap-004 功能批终版（2026-12-21，一次交付·任务书 v2.5）
- **返工 7 项**：B-91 守卫（day._sheriff_election `if not resume and not _election_speeches(...)`）／window_24／self_vote_allowed 测试修正／b73 口径 A（skip 集排除 MANIFEST·HANDOFF）／B-87 参数注解（parse 三公共函数＋day 四函数＋types.domain_of）／B-92 记账／B-83 Q-04 声明在场
- **顺手修 13 项**：X-01 detonate 不吞目标／X-02 恐惧条目对 AI 渲染（private 注册表）／S-01 smoke 死码／PK-1 竞选 PK 时序（平票→PK 发言→重投）／X-03 警惕分支去身份条件／X-05 vote_intent 拒 bool 兼容 str／X-06 适配器传 meta／人类输入对称化（上警·退水·警长票·归票重问×3）／B-3 parse_seat 动词优先／appearances 写入（轮换改 seating 相位，appearances 保留为观察数据）／farewell AI 座位数读实况／eval n=0 防除零＋postgame 无 key 跳 farewell／test_v02 强断言（seed 待定如实标注）
- **A 组**：A-04 engine/private.py 注册表（X-02／B-7 随注册表生效）；A-05 engine/schema.py（validate_action/validate_snapshot/reject→events）；A-06 review 依赖倒置（ports.review_sink，未注入跳过回写）
- **F-01**：_can_vote_sheriff（读法 B）；ever_ran_for_sheriff／pk_candidates 两键（STATE_KEYS 53→55）
- **G-03**：engine/glog.py——SNAPSHOT_FIELDS 9 字段；写点 decide/speech/vote/knife；attach 入 GameArchive
- **D-06**：personas/*.yaml ×15＋schema.json＋relationships.yaml（AI↔AI 双向声明校验）；config/seating.py；engine/persona.py（三处文本修正；AI 属性守卫三层；≤1200 字）；agents/persona.py；tools/import_personas.py；state/prompts 接线（卡缺回退 config 条目）
- **D-05**：engine/speech_rules.py＋data 三 YAML（三段式／禁忌／法官台词／12 人设 few-shot）；day._polish_speech 骨架校验重写＋输出层科技词守卫
- **E-01**：scoring 扩字段＋四维纯函数（speech/team/rules/adapt；缺数据 50；clamp）；invalid_targets（night._pick_target）；emotion._attack_targets 抽纯函数；review.hard_dims＋四维明细；金丝雀 42→44
- **E-02**：engine/database.py（入库／相似局面／画像／失误库／分库样例／basis_for 刀口依据）
- **C-01**：night._night_talk 夜聊 ≥3 轮（画像依据＋前文引用＋P-02 否定不计提案）；knife 快照；黑板全文
- **D-01~04／D-07**：用药博弈提示／策略 desc 进 prompt／留验·用药节奏／归票·冲票·保票分层（vote_layers）／engine/badgeflow.py（画像推导目标；11 号可接警徽；无口信）
- **E-03**：engine/learning.py（跨局提示＋速度控制／战术提炼／对手建模／vote_weights 提示层／局内提醒／失误库吸收）；meta.familiar_block 尾部接线
- **B-01／B-02**：web/app.py 私密面板＋观察面板（只读、不进 prompt、静态 grep 守卫）；发言/夜聊/日志全文
- **X-09（独立新发现·基线缺陷）**：ports 无 install(decisions)——生产入口从未注入 decider；本批补 ports.install＋web/eval/postgame 三入口接线
- **G-01/G-04**：config.resolve_provider（座位级 env＞全局 env＞占位表＞回退；seat_providers 可观测）；MODEL_ROUTER 快照化＋router_matches_runtime
- **G-02**：pyproject.toml（ruff/mypy/coverage/radon/vulture）＋vulture 白名单（未实跑）
- **计数终版**：STATE_KEYS 55；金丝雀 44；tests/ 35 文件；项目 99 文件（b73 口径：不含 docs/、data/、运行态）
- **过渡红声明（落盘树内已知）**：test_night `_collect_wolf_stances` 旧名（包 13 改 `_night_talk` 口径）／test_state seat_plan（包 13 改 seating）／test_structure b73·README 计数（包 14 同步 99·35）——三处在包 13/14 转绿；其余新增用例静态可绿（纯迭代未运行）
- **已知口径与遗留**：b73 skip 集整目录排除 data/（3 份提交资产不计入，v21.1 建议 data/*.json）；_polish_speech 圈复杂度 11 超 Q-04（声明在案）；两套档案（meta.json dims＝同行评审／database.json dims＝硬指标）分喂 familiar_block 两段，v21.1 可统一；vote_weights 未接计票（提示层数据产品）；/api/log 全量拉取（v22 增量化）；X-07/X-08 审计条目内容待项目方确认
- 四关：纯迭代未运行——脚本齐备＋静态推演；v22 首跑为准
