# 架构（v22.0-snap-007）
## 1. 分层与依赖方向（单向）
config（规则与座位）→ engine（严格层→夜昼→结算→认知→学习）→ agents（决策/提示词/人设/LLM/评审）→ web/scripts（入口与注入）。
铁律：engine 不 import agents/web/scripts（tools/import_graph.check 核）；ports 是唯一边界（install/install_fake/install_review/reset）；tests 只被测试 import。
包级图：agents→engine 单向；engine→config；web/scripts→engine+agents；无循环（R22-04 checker）。
## 2. 严格状态层（engine/types.py）
STATE_KEYS＝七域并集恰 55 键（core/sheriff/day/mind/night/wolf/meta）；slots＋__setattr__ 白名单＋状态键白名单；domain_of 反查。records.Death/Vote 数据类（Mapping 协议，dict(d) 成立）。S22-01：enums（Role/Phase/DeathCause/ElectionState＋TRANSITIONS）、ports.Decider Protocol、零 Any 白名单见文件头。
## 3. 一局的生命周期
state.new_game（seating slug→persona 装卡；wolf_strategy/wolf_jumper 初始化）→ run_game：night.run_night（夜序 NIGHT_HANDLERS；狼队夜聊 ≥3 轮＋反驳轮＋提案聚合；_pick_target 统一解析＋重问一次＋invalid_targets 计数）→ night._resolve（Death 落 pending_deaths）→ day.run_day：settle.settle_chain(dawn)（幂等/白名单/免疫/胜负穿插/事件 emit）→ 警长竞选状态机（pending/interrupted/cancelled/done）→ 发言轮（ports.ask_speech→_polish_speech 四闸：骨架/预告/事实核查/科技词→软截断）→ 警长归票 → 投票（D-04 分层；_collect_ballots 归票锚定；护栏 _check_vote_reason）→ PK → 放逐（白痴翻牌/警徽流/遗言）→ check_win（屠边，无屠城 D-19）→ 局终 record_game/database.record_game/learning.absorb_game_errors/review。

结构分层（v22.1）：night.py／day.py 只留编排门面（run_night＋NIGHT_HANDLERS 注册／run_day＋_speech_round），对局环节分房——night_actions（神职行动）、wolf_talk（狼队协商与刀口）、night_resolve（夜间结算）、day_speech（发言闸）、exile（决斗/自爆/投票放逐）、election（警长竞选）；门面转出全部名字，对外接口与对局行为不变。
## 4. 信息边界（P-06/R-21-7）
prompts.private_info 只渲染该玩家应知：角色条目经 engine/private 注册表；狼队黑板仅知情狼；刀口战果仅知情狼；刀口告知仅女巫；守墓验尸仅守墓人；互不知晓者零队友信息；performed 永不读取；observe 路由不进任何 prompt（tests/test_observe 静态 grep；audit.machine_proof_not_in_prompt）。公共板 board/evidence 只读公开记录。
## 5. 认知层链（C 组）
board.build/render（≤600 token）→ evidence.fact_sheet/check_fact（事前清单；清单外＝猜测）→ ledger.build/contradictions/rewrite_needed（狼可撒谎不可自相矛盾）→ belief.menu/top_menu/override（LLM 覆盖须理由）→ logic.generate/render_table/read_action（正/反/反反；wolf_score=tanh；新手无反读；≤400 token Top3）→ factions.clusters/faction_bias → reveal.threat_score/reveal_decision。二层信念：private 渲染"他认为我是…"。
## 6. 学习层（D 组）
rules_registry.REGISTRY 七类规矩＋check/apply_fixes/four_checks/promote/demote（AUDIT_LOG）；lessons.Lesson/Skill/StyleVector/LearningProfile＋LessonStore（去重/衰减/巩固）＋similar_cases/few_shot_from_cases/soft_signals/absorb_soft_signals/reflect_on_game/render（≤300）；diversity.distance/diversity_index/too_close/novelty_score/counter_consensus_keep/exploration_epsilon/convergence_alert/learning_source_split（身份锚 IDENTITY_FIELDS）；wolfplan.pick_jumper/pick_strategy/frame_line/apply。
## 7. 决策与调用（A 组）
ports.ask_decide→decisions.ai_decide→llm.call_llm（resolve_provider 路由；timeout=60；429 指数退避；熔断 BREAKER_FAILS/COOLDOWN；失败写 llm_failures/llm_failure_log；trace 十字段；L-2 推理只入 trace；set_phase 分相位 cost_ledger）。结构化输出：actions.install_parser(StructuredParser|RegexParser)，默认 Regex（旧路径），校验失败重问一次（C-03）。并行：ports.ask_many（TALK_MODE sequential|simultaneous，Semaphore）。
## 8. 事件溯源（S22-03）
events.Event 冻结（seq/day/phase/kind/actor/detail）；emit 局内序号单调；fold 幂等；与 settle_chain 双轨对照（tests/contracts）。glog 快照九字段＋事件列；snapshot_state 带 prompt_version（N22-06）。
## 9. 界面与观察（W/N）
蓝图分层（v22.1）：web/app.py 留工厂（app／共享一局 GAME·COMM·THREAD／开关／_install_all／_run／DEBUG 路由，160 行）；路由分三张蓝图——routes_game（对局，12 条）、routes_eval（评测档案，15 条）、routes_workshop（工坊，3 条）；页面骨架 web/pages._page；蓝图经 web.state.S 在调用时读 web.app 模块属性（契约测试 W.GAME = … 照旧有效）。
web/app.py 路由表 ROUTE_TABLE：既有七路由契约不变；v22 新路由全部只读、开关默认关（SSE_ON/CF_ON/COACH_ON/DEBUG_ON）；观察页全文、按座位筛选；时间线 timeline.build/compare_decisions；回放 replay.snapshot/days/render/step；私密面板可视化 profiles.private_viz（演化日志＋多样性 SVG＋读法表含对人类的读法）；导出 export.to_json/html/markdown＋desensitize；档案 profiles.leaderboard/profile_page；成本 cost.summary/alert/report；规则卡 workshop.rules_cards；场景 scenarios.names/build；评分 judge.aggregate_ratings；工坊 workshop.validate_board/persona/scenario。
## 10. 基础设施（R 组）
database.Repo/UnitOfWork/Result/HOT/UNIFY_DIMS/install_repo（热路径无盘 I/O）；meta.familiar_block_db/tactic_line_db/UnitOfWork/Result；cassette（prompt_hash→响应；RECORD/REPLAY 默认关；desensitize；wrap Decider）；audit.audit_prompt/intercept/assert_public_only/machine_proof_not_in_prompt（注入语料 ≥5）。
## 11. 开关全表（默认值）
| 开关 | 默认 | 作用 |
|---|---|---|
| SLIM / prompts.set_variant | default（12K） | 动态区 6K＋salience 降级 |
| SSE_ON | False | /api/sse 流式（游标＋背压） |
| CF_ON / counterfactual.CF_ENABLED | False | 反事实分支（副本只读） |
| COACH_ON / coach.COACH_ENABLED | False | 复盘教练（预算 1） |
| DEBUG_ON / debug.DEBUG_ENABLED | False | /debug 路由与单步/覆盖/分叉/注入 |
| ports.TALK_MODE | sequential | 夜聊并行采集 |
| cassette.RECORD/REPLAY | False | 卡带录制/回放 |
| judge.JUDGE_ENABLED | False | LLM-as-judge |
| persona.EVOLUTION_ENABLED | False | 人格演化（上限 0.1，身份锚） |
| llm.ROUTING_ENABLED | False | 多模型路由表 |
| database.HOT_CACHE / UNIFY_DIMS | False | 库缓存／dims 合一 |
| speech_rules.SLANG_GUARD | False | 黑话守卫 |
| decisions.TWO_STAGE / speech_pipeline.PIPELINE_ON | False | 两阶段发言／N=3 择优 |
| llm.AUDIT_ON / rules_registry 启用 / commentary.COMMENTARY_ON | False | 拦截／规矩闸／解说 |
## 12. 数字同源
146 文件（b73 口径）｜engine 56｜tests/ 35 文件顶层（另 contracts 7／chaos 3）｜45 条金丝雀——README／本文／tests/test_structure.py 三处同源。
