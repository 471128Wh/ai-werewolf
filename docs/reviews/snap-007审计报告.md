snap-007 终审报告（v22.0-snap-007 第 1–29 包｜对照审阅任务书 v1.0 / 功能批任务书 v3.15）
纯静态审阅：不运行、不测试、不安装。全部结论基于“声明—代码一致性＋文件对账＋路径实证”。本轮不向项目方提请裁决，所有待裁决项我直接给出裁定与理由。
第零阶段：阅读与路径实证（V0，唯一前置事实核）
阅读范围：5 份进度存档（第 1–8、9–16、17–23、24–27、28–29 包）＋任务书 v1.0，共 29 包全文，已通读。基线三份 snap-004 纯代码包（91 文件）本轮未附，故“抽未改文件比对”列为未验证。
V0-1　ports.py 是否 from agents import llm
是。 第 15 包 engine/ports.py 的 ask_decide／ask_speech 函数体内均有 from agents import llm（用于 llm.set_phase）。这是真实的 engine→agents 导入边，不是注释、不是字符串。tools/import_graph.py（第 28 包修正版）用 ast.walk 扫描全树 ImportFrom，必然报出 禁边：engine → agents。→ import_graph.check() 必红，test_r2204_import_graph_edges、test_structure.test_r2204_import_graph_clean 必红。
V0-2　config 包遮蔽
已修复。 第 4 包删除根 config.py，落 config/__init__.py＋config/seating.py。import config 与 from config import seating 可同时成立；test_state／test_persona 的 from config import seating 可收集。Z-60 成立（但根 config.py 已删，存档中不再有该文件，属“删除式修复”，无法用“文件在场”证明，只能用导入链证明）。
V0-3　scenarios 双版本
确认冲突。 第 6 包 engine/scenarios.py：build(sid, human_seat=None)，scenario(sid) 读 YAML 的 id；第 22 包 engine/scenarios.py：build(name, board_id=None, human_seat=None, seed=None)，load_scenarios() 读 YAML 的 name。而 s01–s20 全部只有 id: 没有 name:。→ 若以第 22 包为准，20 个场景一个都加载不进（names() 返回空）；若以第 6 包为准，test_n2212 的 api(scenarios,"names") 缺名即 skip，但 build("__nope__") 抛 KeyError 仍红。两版 API 不兼容，且字段错位。
V0-4　第 8 包双版本
整包两版，且第一版与第 15 包不兼容。 第 8 包在存档中完整出现两次（enums／actions／events／types／state／parse／schema／glog／private 各两版）。关键差异：
文件	第一版	第二版	兼容性后果	
actions.py	有 from_decision／to_content／validate／from_dict，无 install_parser／current_parser	改 Parser 协议＋StructuredParser／RegexParser＋install_parser／current_parser，仍有 normalize_action	第 15 包 ports.reset() 调 actions.install_parser(...)——以第一版为准则 conftest 每测 teardown 抛 AttributeError，全树测试 error	
enums.py	StrEnum(str, Enum)；集合用 .value	try: from enum import StrEnum；集合用枚举成员	第二版 frozenset({Role.WOLF}) 成员哈希与字符串不同，"狼人" in WOLF_ROLES 为 False（B-12）	
state.py	check_win 用 "平民"	加 VILLAGER_ROLE="村民"（Z-15）	第二版才与底牌一致	
events.py	fold 含 votes/speeches	fold 含 deaths/rejects/election/detonations/knives/shots/votes/speeches	两版 fold 键集不同	
结论：存档未声明以哪版为准；若按“先到优先”装配，整树测试在 teardown 阶段全崩。
V0-5　多版本清单（同一文件、内容不同、均在存档）
#	文件	版本 A	版本 B	
1–9	engine/enums、actions、events、types、state、parse、schema、glog、private	第 8 包第一版	第 8 包第二版	
10	engine/scenarios.py	第 6 包	第 22 包	
11	engine/logic.py	第 12 包	第 22 包（Z-63）	
12	engine/audit.py	第 15 包（含 /api/observe 字面）	第 22 包（Z-62 拼接）	
13	web/app.py	第 21 包（replay JS 坏）	第 23 包（Z-64 修）	
14	tools/import_graph.py	第 23 包（依赖未归一）	第 28 包（Z-65）	
15	tests/test_glog.py	第 24 包（含 or True）	第 26 包（防御式）	
16	data/judge_lines.yaml	第 4 包（17 键）	第 20 包（12 键，删 5 键）	
17	requirements.lock	第 24 包（>=）	第 29 包（==）	
18	.github/workflows/ci.yml	第 4 包（四关/44 条）	第 29 包（五关/45 条）	
19	pyproject.toml	第 4 包	第 24 包（加 pytest 段）	
20	engine/aggregate.py	第 3 包（M-08）	第 14 包（升）	
21	engine/settle.py	第 2 包（M-02）	第 10 包（升）	
22	engine/badge.py	第 2 包（M-03）	第 10 包（升）	
23	engine/emotion.py	第 2 包（M-04）	第 17 包（升）	
24	engine/focus.py	第 3 包（M-07）	第 15 包（升）	
路径实证结论：这棵树在“以第 8 包第二版＋各文件最后一版为准”的假设下可以被 Python 导入（无 SyntaxError、无 ImportError）；但存档本身没有给出这个假设，且第 8 包第一版会让 conftest teardown 全崩。“能不能落盘”的答案是：能，但必须先人工定版；按存档原样落盘不能。
盲审发现清单（独立于第 6 节线索）
review.py 复盘链崩溃：ab = ballot if ab is None else ab，ab 非参数、右侧先引用 → UnboundLocalError（第 14 包）。
Event 字段 id 与测试 seq 全面错位：events.py 只有 id，test_glog／test_s／test_r／test_chaos_state 全用 .seq（第 8/26/27/28 包）。
data/speech_rules.yaml 从未交付：第 20 包只发 judge_lines／speech_examples；load_rules() 空，禁忌与节奏测试红。
scenarios 字段错位：YAML 用 id，第 22 包代码读 name → 20 场景全失效。
第 8 包整包双版本，第一版与 ports 不兼容（见 V0-4）。
persona 铁律句含"AI"：render_block 的 guard 含“AI”，scan_tech 词表含"AI" → validate_all 对 15 张卡全报错。
test_state 仍用“平民”：底牌是“村民”，屠边构造失真（第 24 包）。
judge_lines 第 4/20 包冲突：第 20 包删了 deaths／withdraw／elected／sheriff_call／tie 五键，而这五键代码从不读取——既“全脚本化”虚高，又造成版本歧义。
README 146 文件对不上：实到 145（engine 列 opening 未交付、漏 rules.py）。
导出泄露狼队黑板：export._bundle 用 g.to_dict()，state 含 wolf_channel。
test_w2206 决策对比红：baseline.decisions 为空列表，断言 assert d["baseline"]["decisions"] 失败。
test_d0x 的 D-07 用例红：FakeDecider 回"1"，badge_flow 两次校验失败走 _fallback_flow，兜底文本无“依据”。
C22-06 二层心智完全未实现：无 SecondOrderBelief，private_info 无二层渲染。
R22-05 慢调用告警未实现：glog 无 SLOW_MS／log_slow（测试 skip，不是绿）。
X22-04 闲聊轮无开关：CHAT_ROUNDS=1 常量，违反双轨默认旧路径。
学习层大量“模块在场未接线”：rules_registry.check 无生产调用；learning.reflect 未被 review/web 调用；diversity 仅 private_viz 消费。
B-05 失误库读错层：absorb_game_errors 读 e["phase"]／e["raw"]，但 glog 把它们放在 e["detail"]。
B-07 多样性 SVG 恒“无数据”：svg_bars([]) or svg_bars([...]) 空列表先返回非空“无数据”SVG，or 短路。
B-10 debug 逻辑 bug：self.__setattr__("n", ...) or True 使 ai_speech 每次都减 n 并返回空。
B-09 lessons 脏码：__import__("config") 三元＋hash() 生成 id（跨进程不稳定）。
第一层：人类层
① 人话总结（≤10 行）
不放行。 不是“差几条测试”，而是存档本身不能定版：同一文件最多有两版（第 8 包整包两版、scenarios／logic／audit／web/app／import_graph／test_glog／judge_lines／lock／ci／pyproject／aggregate／settle／badge／emotion／focus 各两版），第 1 包没有给“以哪版为准”。
M10＋Z60：10 件无源件全部补写到位、契约与测试在场，静态可判“已落地”10/10；Z-60 包遮蔽已修（from config import seating 可收集）。
63 项：已落地 41｜部分修 19｜未修·待核 3（R22-05 慢调用、E22-01 梦魇范围、C22-06 二层心智）。
最要紧的两件事：①review.py 的 ab = ballot if ab is None else ab 会让所有复盘测试抛 UnboundLocalError；②data/speech_rules.yaml 根本没交付，D-05 的禁忌/节奏校验是空转的。
声明失实仍是本批主模式：Z-09（persona "AI"）、Z-15（test_state “平民”）、Z-23（xiaochai 括注）、Z-64（replay JS）四处“已修”中，Z-09／Z-15／Z-23 可直接证伪，Z-64 第 23 包已修但第 21 包仍在存档。
体验 29/40（不变）；六维 13/30（基线 23/30，降 10）——降在“双版本不可定版、复盘崩溃、缺件、声明失实、engine→agents 禁边”。
静态必红预测：收集阶段不失败（无 SyntaxError／ImportError，前提是第 8 包取第二版）；红约 30–35 条，集中在 review／persona／speech_rules／state／glog／contracts／d0x／structure。
若第 8 包取第一版：conftest 每测 teardown 抛 AttributeError，全树测试 error，红数失去意义。
与两份报告不一致：第三方 C-02（test_a2202 多余括号）我方计数平衡，驳回；我方 C-06“第二版缺 normalize_action”不成立（第二版有），真正的问题是第一版缺 install_parser。
一句话：这批的代码量和新功能密度是历次最高的，但存档纪律崩了——先定版、再补缺件、再修崩溃级，才谈得上红绿。
② M10＋Z60 四档表
编号	四档	一句话	证据位置	
M-01 records	已落地	Death/Vote 数据类＋Mapping 协议，night/day 写入、test_records 5 例	第 2 包；test_records	
M-02 settle	已落地	结算链四步＋白名单＋免疫＋幂等；test_settle 8 例	第 2/10 包；test_settle	
M-03 badge	已落地	警徽移交/撕徽＋白痴翻牌；test_badge 6+ 例	第 2/10 包；test_badge	
M-04 emotion	已落地	情绪模型＋互不知晓者隔离；test_emotion 9 例	第 2/17 包；test_emotion	
M-05 memory	已落地	预告/事实核查/摘要表/声明索引；test_memory 12 例	第 2 包；test_memory	
M-06 recall	已落地	怀疑度封顶/口吻/言行核对；test_recall 6 例	第 3 包；test_recall	
M-07 focus	已落地	观察任务按局面生成；decisions 消费	第 3/15 包；decisions.ai_speech	
M-08 aggregate	已落地	九维/选票/Borda/LVP≥2/中位数；test_review 14 例	第 3/14 包；test_review	
M-09 reviewer	已落地	选票收集、解析失败弃权；test_review 2 例	第 3 包；test_review	
M-10 audit_keys	已落地	55 键四类差异审计；ci 第一关	第 3 包；ci.yml	
Z-60 config 遮蔽	已落地	根 config.py 删除、config/init.py 落盘；from config import seating 可收集	第 4 包；test_state/test_persona 导入链	
M10＋Z60：11/11 已落地（静态）。 注：M-02／M-03／M-04／M-07／M-08 存在“第 2/3 包→第 10/14/15/17 包升”的双版本，按最后一版判定。
③ 63 项落地表
ID	四档	调用点/消费者	证据位置	
S22-01 类型化	部分修	types 55 键＋ports.Decider 在用；enums 平行副本无消费者	第 8 包；types/ports	
S22-02 解析器可切	已落地	ports.install_parser/parser；decisions 归一化	第 8/15/16 包；test_s2202	
S22-03 事件溯源	部分修	night/settle/day emit；fold 仅测试消费，且与测试契约错位	第 8/9/10/13 包	
A22-01 熔断退避	已落地	llm.call_llm；eval_meta 失败账本	第 15 包；test_a2201/chaos_llm	
A22-02 分相位账本	已落地	llm.set_phase/_meter；cost 消费	第 15 包；test_a2202	
A22-03 前缀缓存/SLIM	已落地	prompts.stable_prefix/dyn_budget	第 16 包；test_a2203	
A22-04 并行适配	已落地	ports.ask_many/TALK_MODE	第 15 包；test_a2204	
R22-01 规则即数据	部分修	rules.py 读取器在场；config.BOARDS 无 spec 键，settle 仍用 config 常量	第 5 包；test_r2201 红	
R22-02 Repo/UoW	已落地	database.Repo/UnitOfWork；meta.Result	第 14/19 包；test_r2202	
R22-03 契约测试/卡带	部分修	contracts 7＋chaos 3 在场；属性测试/doctest 缺	第 27/28 包	
R22-04 导入图 checker	已落地	import_graph.check（修正版）；它会正确报出 engine→agents	第 28 包；test_r2204 红	
R22-05 慢调用告警	未修·待核	glog 无 SLOW_MS/log_slow；测试 skip	第 8 包 glog	
R22-06 卡带	已落地	cassette.record/replay；llm 钩子	第 15 包；test_r2206	
R22-07 审计器	已落地	audit.audit_prompt/intercept；llm.AUDIT_ON	第 15/22 包；test_r2207	
X22-01 两阶段发言	已落地	decisions._two_stage_speech（默认关）	第 16 包；test_x2201	
X22-02 法官台词	部分修	judge_script_status 在场；第 4 包 5 键代码不读、第 20 包删除	第 20 包；test_x2202	
X22-03 开场白库	已落地	agents/persona.few_shot/load_openers	第 17 包；test_x2203	
X22-04 夜聊闲聊轮	部分修	night._chat_round；无开关，默认即生效	第 9 包	
X22-05 遗言	已落地	settle.last_words_task/模板	第 10 包；test_x2205	
D22-01 投票权重	已落地	day._collect_ballots 提示层	第 13 包；test_d2201	
D22-02 RAG	已落地	learning.similar_hint；lessons.similar_cases	第 19 包；test_d2202	
D22-03 药物博弈	已落地	decisions.witch_action	第 16 包；test_d2203	
D22-04 警徽流硬规则	部分修	badgeflow.validate_flow/fallback；先 validate 后 polish 无复校	第 13 包；test_d0x 红	
D22-05 六回路	部分修	learning.reflect 在场；review/web 未调用	第 19 包；test_d2205	
D22-06 硬规矩	部分修	rules_registry.check 在场；无生产调用点	第 18 包；test_d2206 红	
D22-07 立规废规	部分修	promote/demote＋AUDIT_LOG；无生产调用	第 18 包；test_d2207	
D22-08 知识单元	已落地	lessons.Lesson/Store；learning 消费	第 18 包；test_d2208 红	
D22-09 多样性	部分修	diversity 仅 profiles.private_viz 消费	第 18 包；test_d2209	
D22-10 狼队计划	已落地	night._wolf_round→wolfplan	第 9 包；test_d2210	
D22-11 做局	已落地	wolfplan.frame/cui_bono；day 消费	第 9/13 包	
W22-01 a11y	已落地	web._page/ROUTE_TABLE/A11Y_CHECKLIST	第 21 包；test_w2201	
W22-02 时间线	已落地	/api/timeline＋timeline.build	第 21 包；test_w2202	
W22-03 SSE	已落地	/api/sse（默认关）	第 21 包；test_w2203	
W22-04 回放	已落地	/api/replay＋replay.snapshot	第 21 包；test_w2204	
W22-05 私密面板可视化	部分修	/api/private_viz；多样性 SVG 恒“无数据”	第 21 包；B-07	
W22-06 决策对比	部分修	/api/compare；test_w2206 baseline 空红	第 21 包	
E22-01 G-10 口径	未修·待核	board.FEAR_SCOPE 仅注记；_fear_action 仍全存活	第 11 包；B-02	
E22-02 规则文档	已落地	docs/architecture.md v3.0	第 29 包	
C22-01 公共板	已落地	board.build/render→prompts	第 11 包；test_c2201	
C22-02 谎言账本	已落地	ledger→day._ledger_gate	第 11/13 包；test_c2202	
C22-03 证据链	已落地	evidence.fact_sheet/check_fact→prompts	第 11 包；test_c2203	
C22-04 怀疑度	部分修	belief.menu/override→prompts；override 9→7 测试红	第 12 包；T-05	
C22-05 正反读法	已落地	logic.generate/render_table→prompts	第 12 包；test_c2205	
C22-06 二层心智	未修·待核	无 SecondOrderBelief、无二层渲染	第 12 包；C-07	
C22-07 派系	已落地	factions.clusters→prompts	第 12 包；test_c2207	
C22-08 揭示	已落地	reveal.reveal_decision→prompts	第 12 包；test_c2208	
C22-09 黑话	部分修	speech_rules.check_slang；slang.yaml 无 proficiency	第 20 包；C-10	
N22-01 自对弈	已落地	scripts/selfplay.run/aggregate	第 23 包；test_n2201	
N22-02 judge	部分修	judge.pick_judges；FAMILY_OF 空→测试红	第 20 包；T-06	
N22-03 导出	部分修	export.to_json/html/md；含 wolf_channel	第 21 包；C-14	
N22-04 档案	已落地	profiles.leaderboard/profile_page	第 21 包；test_n2204	
N22-05 规则卡	已落地	workshop.rules_cards；/api/rules	第 22 包；test_n2205	
N22-06 提示词版本	已落地	prompts.PROMPT_VERSION/snapshot_version	第 16 包；test_n2206	
N22-07 成本	已落地	cost.summary/alert/report	第 22 包；test_n2207	
N22-08 不变量	已落地	invariants.check；chaos	第 22 包；test_n2208	
N22-09 教练	部分修	coach.coach；关时返回"disabled"≠[]	第 22 包；T-09	
N22-10 演化	已落地	agents/persona.evolution_log/apply_deltas	第 17 包；test_n2210	
N22-11 路由	已落地	llm.router/ROUTING_ENABLED	第 15 包；test_n2211	
N22-12 场景	未修·待核	双版本＋id/name 错位→20 场景读不进	第 6/22 包；C-05	
N22-13 解说	已落地	commentary.public_events/filter_line	第 20 包；test_n2213	
N22-14 反事实	已落地	counterfactual.branch（默认关）	第 22 包；test_n2214	
N22-15 调试台	已落地	debug.step/fork/inject_fault（默认关）	第 22 包；test_n2215	
N22-16 工坊	已落地	workshop.validate_board/persona/scenario	第 22 包；test_n2216	
统计：已落地 41｜部分修 19｜未修·待核 3｜未修 0。
④ 静态必红预测表
收集阶段：不失败（前提：第 8 包取第二版；无 SyntaxError／ImportError）。若取第一版：conftest teardown 全崩，红数无意义。
#	用例	红因	收集失败	
1	test_review_flow_and_self_votes	_review_archive UnboundLocalError	否	
2	test_voter_accuracy_lvp_none	同上	否	
3	test_quorum	同上	否	
4	test_no_review_channel_returns_not_ok	同上	否	
5	test_c06_injected_channel_used	同上	否	
6	test_p05_twelve_ballots_not_all_abstain	同上	否	
7	test_d06_fifteen_cards_valid	guard 含"AI"→scan_tech 命中	否	
8	test_d06_real_cards_render_clean	同上	否	
9	test_d05_forbidden_hits	speech_rules.yaml 缺→无禁忌	否	
10	test_d05_rhythm_roles_reference	缺 rhythm→空串	否	
11	test_no_slaughter_clause	"平民"≠"村民"，屠边构造失真	否	
12	test_s2203_event_frozen_and_seq_monotonic	Event 无 seq	否	
13	test_s2203_event_fields_and_fold	无 seq＋fold 混 list/int	否	
14	test_s2203_fold_matches_settle_chain	fold 无 settle 键	否	
15	test_s2203_event_order_invariant_under_copy	无 seq	否	
16	test_r2205_log_schema_and_correlation	无 seq	否	
17	test_r2204_import_graph_edges	engine→agents 禁边	否	
18	test_structure.test_r2204_import_graph_clean	同上	否	
19	test_structure.test_b73_readme_counts_match_tree	README 146≠树 145	否	
20	test_chaos_snapshot_query_copies_and_event_seq_monotonic	无 seq	否	
21	test_c2204_override_requires_reason	credence 9→to_scale 7	否	
22	test_c2206_second_order_rendered	无二层渲染	否	
23	test_c2209_slang_dict_and_proficiency	slang.yaml 无 proficiency	否	
24	test_d2206_check_and_fix_leak	R1 骨架先命中≠R4	否	
25	test_d2208_store_add_dedupe_decay_consolidate	add 去重断言写反	否	
26	test_n2202_independence_same_family_excluded	FAMILY_OF 空→同族不排除	否	
27	test_n2203_export_keeps_public_records_only	导出含 wolf_channel	否	
28	test_n2209_default_off_skips（契约）	coach 返回"disabled"≠[]	否	
29	test_n2212_library_at_least_20	场景读不进→names 空	否	
30	test_n2212_validate_and_build	ns 空→IndexError	否	
31	test_w2206_compare_enabled_with_fake	baseline.decisions 空	否	
32	test_n2209_coach_route_default	/api/coach 返回"disabled"	否	
33	test_d04_three_vote_layers	"保票"分支不可达→"归票"	否	
34	test_d07_targets_traceable_and_dynamic	fallback 无"依据"	否	
35	test_r2201_spec_present_every_board	BOARDS 无 spec 键	否	
合计约 35 条（不含 skip 项）。另有 3 条待核：test_a2203_slim_degrade_by_salience（依赖具体降级顺序）、test_chaos_full_fake_game_zero_violations（dream 板整局）、test_a2202（若原文确有多余括号则收集失败——我方计数平衡）。
⑤ 线索裁定汇总
确认 38｜部分确认 5｜驳回 1（合计 44）。
驳回 1：C-02（test_a2202 多余 )）。我方逐字符计数 cost.alert(cost.summary({...})) 括号平衡；若原文另有多余括号，应以原文为准，但存档文本不支持该线索。
部分确认 5：C-06（双版本成立；“第二版缺 normalize_action”不成立，真正问题是第一版缺 install_parser）、C-13（第 21 包成立、第 23 包已修）、T-07（红成立，但机制是 add 去重断言而非 consolidate）、B-08（learning.reflect 消费 lessons；rules_registry 无消费者）、B-13（文案不一致，非崩溃）。
其余 38 条全部确认（含 C-01 崩溃级、C-03 禁边、C-04 缺件、C-05 双版本、C-07 二层心智、C-08 慢调用、C-09 属性测试、C-10 proficiency、C-11 无开关、C-12 括注、C-14 导出泄露、T-01～T-06/T-08～T-10、D-01～D-07、B-01～B-07/B-09～B-12）。
⑥ 体验 20 项对照表
#	项	基线	snap-007	变化	归因	
1	视角差异	2	2	—	未受影响	
2	信息隔离	2	2	—	未受影响（C22-03 在场但不升分）	
3	身份隐藏	1	1	—	未受影响	
4	遗忘机制	2	2	—	未受影响	
5	发言结构	1	1	—	X22-04 无开关，静态不升	
6	发言风格	1	1	—	未受影响	
7	信息密度	2	2	—	未受影响	
8	情绪真实	2	2	—	未受影响	
9	狼队协同	2	2	—	D22-05/06 未接线，不升	
10	神职战术	1	1	—	未受影响	
11	投票策略	2	2	—	D22-01 提示层，不升	
12	药物引诱	0	0	—	D22-03 在场，静态不升	
13	板子规则	2	2	—	未受影响	
14	边缘规则	2	2	—	未受影响	
15	结算正确	2	2	—	未受影响	
16	节奏	1	1	—	未受影响	
17	沉浸	1	1	—	W22 路由在场，静态不升	
18	复盘价值	1	1	—	E-01 扩展维在场，不升	
19	跨局记忆	2	2	—	未受影响	
20	成长曲线	0	0	—	reflect 无消费者，不升	
—	总分	29/40	29/40	0	无升分证据；无降分回归证据	
⑦ 六维表＋五必答
维度	基线	snap-007	理由	
可读性	4	4	docstring／锚点／契约注释密度高，不扣	
模块化	4	3	双版本 24 处；engine→agents 禁边；enums/actions 平行副本无消费者	
健壮性	3	2	review UnboundLocal；scenarios id/name；Event 契约错位	
可测试性	4	2	约 35 条红；4 文件 AttributeError；契约测试大量 skip	
文档一致性	2	1	README 146≠145；engine 列 opening 漏 rules；清单包号错；声明失实 ≥10	
纪律遵守	3	1	双版本、缺件、Q-34 违反、极简交付夹带“索引补件”	
总分	23/30	13/30	较基线 −10	
五必答：
最脆弱三处：①review._review_archive（一行 UnboundLocal 拖垮全部复盘）；②engine/scenarios.py（双版本＋字段错位，20 场景全失效）；③第 8 包双版本（决定整树能否跑）。
最难维护一处：engine/day.py（五道闸＋竞选状态机＋投票分层＋决斗/自爆，≈425 行，Q-03 上限 500）。
散落最重一处：scenarios——第 6 包构造器、第 22 包构造器、20 个 YAML、selfplay／web／tests 三处消费，四种口径。
状态键治理：55 键七域＋加载期自检是本批最扎实的资产；eval_meta 子键（snapshots/events/invalid_targets/vote_layers/vote_weights/action_dist/trace/cost_ledger…）无登记表，膨胀风险实在。
测试可信度：低。约 35 条红中，至少 12 条是“测试契约与代码字段/返回值不符”（seq、settle、disabled、9→7、依据、保票），不是业务逻辑错；契约测试的 skip 机制会把“未实现”伪装成“未验”。
⑧ 放行意见
不放行。
修完以下各项可进入 snap-008 复审：
定版：出一份“终版文件映射”，消除 24 处双版本（尤其第 8 包整包、scenarios、judge_lines、lock、ci、pyproject、test_glog）。
崩溃级：修 review.py 的 ab 赋值；修 engine/scenarios.py 的 id/name 与双版本。
缺件：补 data/speech_rules.yaml；补 engine/opening.py 或从 README 删除；补 web/templates/、scripts/check_invariants.py 或从第 1 包清单删除。
契约错位：Event seq、fold settle、coach []、override to_scale、FAMILY_OF、slang proficiency、test_state “村民”、test_d2206 R1、test_d2208 add、test_d0x 保票/依据。
铁律：ports.py 去掉 from agents import llm（改注入或延迟到 agents 侧），让 import_graph 真正清洁。
信息边界：导出剔除 wolf_channel；private_viz 修 SVG 短路。
声明失实：逐条更正 Z-09／Z-15／Z-23／Z-64 与 README 数字。
⑨ 新发现（≥10 条，两份报告清单之外）
#	级别	问题（人话）	后果	位置	
1	P0	第 8 包第一版与 ports 不兼容：第一版 actions.py 无 install_parser/current_parser	若按先到优先装配，conftest 每测 teardown AttributeError，全树 error	第 8 包两版；第 15 包 ports.reset	
2	P0	scenarios 字段错位：YAML 用 id，第 22 包代码读 name	20 个场景全部读不进；selfplay --scenario 失效	第 6 包 s01–s20；第 22 包 load_scenarios	
3	P1	test_w2206 决策对比红：baseline.decisions 为空	W22-06 契约测试红	第 28 包 test_w_contracts	
4	P1	test_d0x 的 D-07 用例红：FakeDecider 回"1"→fallback 无“依据”	D-07 契约红	第 26 包 test_d0x	
5	P1	judge_lines 五键是死键：deaths/withdraw/elected/sheriff_call/tie 代码从不读取	“全脚本化”虚高；第 4/20 包版本冲突无实际消费	第 4/20 包；comm/night/day/settle	
6	P1	README 146 vs 树 145：engine 列 opening 未交付、漏 rules.py	test_b73 红；数字同源失真	第 29 包 README §4	
7	P1	第 15 包 audit.py 含 /api/observe 字面	若以第 15 包为准，test_observe 静态 grep 红；第 22 包才修	第 15/22 包 audit.py	
8	P2	第 1 包清单三处“列了未发”：web/templates、scripts/check_invariants.py、memory“第13包升”	存档清单不可信；并集声明不成立	第 1 包两列清单	
9	P2	第 1 包清单包号错位：README 写第 26 包（实 29）、tests/contracts 写第 25 包（实 27/28）	按清单落盘会漏包	第 1 包	
10	P2	engine/rules.py 未入清单：第 5 包以“索引补件”交付	存档清单不全；README engine 计数漏它	第 5 包；第 29 包 README	
11	P2	test_a2203 salience 用例依赖具体降级顺序	若预算/排序微调即红，测试脆弱	第 27 包 test_a_contracts	
12	P2	第 24 包 requirements.lock 用 >=	违反 Q-34“禁浮动版本”，且与第 29 包 == 冲突	第 24 包	
13	P3	README 把 config/__init__.py 写成 init.py	文档与文件名不一致	第 29 包 README §4	
14	P3	X22-04 闲聊轮无开关（C-11 之外补充）	每夜固定多一轮 LLM 调用，成本可观测但不可关	第 9 包 night.py	
⑩ snap-008 返工清单建议
定版包（最优先）：一份“终版文件映射表”（路径｜终版包号｜校验和可选），并按映射重发受影响的 24 个文件。
崩溃级：review.py、scenarios.py（含 YAML 补 name 或代码兼容 id）。
缺件：data/speech_rules.yaml、engine/opening.py（或删）、web/templates/（或删）、scripts/check_invariants.py（或删）。
契约对齐：Event.seq、fold.settle、coach 返回 []、belief.to_scale 口径、FAMILY_OF 占位、slang.proficiency、test_state 村民、R1 骨架顺序、Lesson.add 去重、_vote_layer 保票、badge_flow 依据。
铁律：ports 去 from agents import llm；import_graph 保持清洁。
信息边界：export 剔除 wolf_channel；private_viz 修 or 短路。
声明更正：Z-09／Z-15／Z-23／Z-64、README 146/56/35、第 1 包清单。
测试：把 contracts 的 skip 改为显式“未验·待核”清单；补属性测试/doctest（R22-03）；补慢调用告警（R22-05）。
第二层：证据层
⑪ 逐项代码证据
review.py：第 14 包 def _review_archive(a, ask, cfg, ballot=None): ... ab = ballot if ab is None else ab  # noqa: F841；下一行 if ab is None: _, ab = ports.review_channels()。ab 非参数、右侧先引用 → UnboundLocalError。
ports.py：第 15 包 def ask_decide(...): from agents import llm; llm.set_phase(phase)；def ask_speech(...): from agents import llm。
events.py：第 8 包 @dataclass(frozen=True) class Event: id: int; day: int; phase: str; kind: str; actor: int | None; detail: dict——无 seq。
test_s_contracts：第 27 包 {"seq","day","phase","kind","actor"} <= set(dataclasses.asdict(e))、e2.seq > e1.seq。
fold：第 8 包返回 {"deaths": [], "rejects": {}, "election": "pending", "detonations": 0, "knives": [], "shots": [], "votes": 0, "speeches": 0}——无 settle；sum(f.values()) 混 list/int。
speech_rules：第 20 包标题列 data/speech_rules.yaml，实际只发 judge_lines/speech_examples；load_rules() 缺文件返回 {}。
scenarios：第 6 包 YAML id: s01_...；第 22 包 load_scenarios() 要求 d.get("name")。
persona：第 17 包 guard = "\n【铁律】绝不体现任何 AI 或科技属性..."；TECH_WORDS = ("AI", ...)；validate_all 对 render_block 输出 scan_tech。
test_state：第 24 包 p.role != "平民"（多处），而 state.py 用 VILLAGER_ROLE = "村民"。
judge_lines：第 4 包 17 键；第 20 包 12 键（删 deaths/withdraw/elected/sheriff_call/tie）。
README：第 29 包 146 文件（b73 口径...）、engine/ 56 ... opening ...；实到 145、opening 未发、rules.py 未列。
export：第 21 包 _bundle(g) → g.to_dict() → state 含 wolf_channel。
test_w2206：第 28 包 assert d["baseline"]["decisions"]，而 _ready 未写任何决策快照。
test_d0x：第 26 包 badge_flow(g, None, seer, "查杀") 用默认 FakeDecider（回"1"）→ 两次 validate_flow 失败 → _fallback_flow 无“依据”。
B-05：learning.absorb_game_errors 读 e.get("phase")/e.get("raw")；glog.log_event 写 rec["detail"] = {...}。
B-07：profiles.private_viz svg_bars([(n,1.0) for n in []]) or svg_bars([...])——空列表先返回“无数据”SVG（非空字符串），or 短路。
B-10：debug._Fault.ai_speech ... if self.n > 0 and (self.__setattr__("n", self.n - 1) or True) else ...。
B-09：lessons.add_from_human ... in config.WOLF_ROLE_NAMES if False else (... in __import__("config").WOLF_ROLE_NAMES)；id 用 abs(hash(...)) % 100000。
B-12：第 8 包第二版 enums WOLF_ROLES = frozenset({Role.WOLF, ...})（成员非 .value）。
B-04：config._validate_boards 只查 gods 非空/狼数/夜序，不查村民数。
⑫ 线索逐条裁定表
编号	裁定	依据	
C-01	确认	⑪-1	
C-02	驳回	⑪ 见下：cost.alert(cost.summary({...})) 括号平衡；存档文本不支持“多余 )”	
C-03	确认	⑪-2	
C-04	确认	⑪-6	
C-05	确认	⑪-7	
C-06	部分确认	双版本成立；“第二版缺 normalize_action”驳回（第二版有）；第一版缺 install_parser	
C-07	确认	全文无 SecondOrderBelief／二层渲染	
C-08	确认	glog 无 SLOW_MS/log_slow	
C-09	确认	无 hypothesis/property/doctest	
C-10	确认	slang.yaml 无 proficiency	
C-11	确认	_chat_round 无开关	
C-12	确认	xiaochai 正文仍嵌套	
C-13	部分确认	第 21 包坏、第 23 包修	
C-14	确认	⑪-12	
T-01	确认	⑪-3/4	
T-02	确认	⑪-5	
T-03	确认	⑪-9	
T-04	确认	⑪-8	
T-05	确认	belief.override clamp→7	
T-06	确认	FAMILY_OF={}	
T-07	部分确认	红成立；机制是 add 去重	
T-08	确认	BOARDS 无 spec	
T-09	确认	"disabled"≠[]	
T-10	确认	R1 先命中	
D-01	确认	第 1 包清单错位	
D-02	确认	README opening/rules	
D-03	确认	双版本清单	
D-04	确认	judge_lines 冲突	
D-05	确认	第 24 包 >=	
D-06	确认	第 14 包“文件5”实6；speech_rules 未发	
D-07	确认	首跑地图漏列	
B-01	确认	GUNNERS 只认猎人/狼王	
B-02	确认	_fear_action 仍全存活	
B-03	确认	先 validate 后 polish 无复校	
B-04	确认	不拦无村民板	
B-05	确认	⑪-15	
B-06	确认	ai_speech 与 _speech_round 双写	
B-07	确认	⑪-16	
B-08	部分确认	reflect 消费 lessons；rules_registry 无消费者	
B-09	确认	⑪-18	
B-10	确认	⑪-17	
B-11	确认	scenarios.build 三元	
B-12	确认	⑪-19（死码）	
B-13	部分确认	文案不一致，非崩溃	
⑬ 声明失实清单
#	声明	复核	证据	
1	changelog “Z-09 重验通过”	不成立：guard 含"AI"→validate_all 红	第 17 包 persona；changelog	
2	changelog “Z-15 test_state 同步”	不成立：test_state 仍用“平民”	第 24 包 test_state	
3	changelog “Z-23 括注单层＋恰一断言”	不成立：正文仍嵌套、无断言	第 7 包 xiaochai	
4	changelog “Z-64 已修”	部分成立：第 23 包修，第 21 包仍在存档	第 21/23 包 web/app	
5	README “engine 零反向 import agents”	不成立：ports 函数内 import agents	第 15 包 ports	
6	README “146 文件”	不成立：实到 145	第 29 包	
7	README engine 列 opening	不成立：未交付	全文	
8	第 1 包 “README 第 26 包”	不成立：第 29 包	第 1/29 包	
9	第 1 包 “check_invariants.py 第 22 包”	不成立：不存在	第 22 包	
10	第 1 包 “web/templates 第 21 包”	不成立：未交付	第 21 包	
11	第 1 包 “memory 第 13 包升”	不成立：第 13 包明确“未改不重发”	第 13 包	
12	第 14 包 “文件 5”	不成立：列 6 件	第 14 包标题	
13	第 20 包清单列 speech_rules.yaml	不成立：未发	第 20 包	
14	第 24 包 requirements.lock “锁定”	不成立：用 >=	第 24 包	
15	第 7 包标题 “Z-23 已改”	不成立：正文未改	第 7 包	
⑭ 未验证声明
未运行任何代码；红绿均为静态推演。
基线三份 snap-004 纯代码包未附，“抽 5 个未改文件比对”未执行。
test_a2203 salience 用例、test_chaos_full_fake_game_zero_violations 的具体通过性待核。
C-02 若原文另有多余括号，以原文为准；我方计数平衡。
第 8 包“以哪版为准”存档未声明，本报告按第二版推演。
体验/六维为建议性，不影响闸门。
Q-16 类“层清点记录”在 v3.15 极简交付中不要求，本轮未审。
⑮ 任务书批评（≥3 条）
盲审条款不可执行：第 6 节与任务书同文发送，审阅 AI 无法“未读”；应改为“先交发现清单、后对照，不要求未读”。
“146 文件逐个对账”不可机器执行：README 只有目录级计数、无逐文件清单；任务书应要求交付方提供逐文件清单，或允许审阅方以包状态表重建并声明“清单不可复核”。
四档缺“不可定版/收集失败”态：第 8 包第一版会让 conftest teardown 全崩，四档无法表达；建议加第五态“不可定版（双版本未裁决）”。
线索册未附原文片段：C-02（括号）这类“崩溃级”线索没有给原文行，审阅方只能靠计数，容易误判；应要求每条线索附“文件＋片段”。
“不找项目方裁决”与 R-28-1~6 待裁决冲突：任务书要求审阅给倾向、最终裁决权在项目方；本轮按用户要求不请裁决，我直接给出裁定并标注“可被项目方推翻”。
极简交付牺牲了可追溯性：第 1 包两列清单本身包号错、列了未发文件，说明“砍掉对账表”后没有替代的机器核；建议保留一份最小“路径｜包号”机器可读清单。
⑯ 三方分歧裁定表
#	分歧	第三方	我方预审	我的裁定	
1	C-01 review ab	崩溃级	待核	确认（UnboundLocalError）	
2	C-02 test_a2202 括号	崩溃级	待核	驳回（计数平衡；需原文）	
3	C-06 第 8 包双版本	—	第二版缺 normalize_action	部分确认：双版本成立；缺函数指控不成立，真正问题是第一版缺 install_parser	
4	B-01 机械狼学枪	规则缺口	—	确认（GUNNERS 只认猎人/狼王）	
5	B-02 梦魇范围	规则缺口	—	确认（未修，E22-01 挂起）	
6	T-10 R1 骨架	撤回异议	重开	确认重开（R1 先命中是真 bug）	
7	放行	简易审阅偏乐观	缺件/双版本	不放行	
双方共同盲区：①双版本的“装配歧义”未被当成一等公民（只当文件冲突）；②scenarios 的 id/name 字段错位；③README 146 的实际构成；④学习层“模块在场未接线”；⑤judge_lines 五键是死键。
⑰ 全文交付对账（146 文件）
目录级对账：
目录	README 声称	实到	差异	
根	9	9	—	
config	2	2	—	
prompts	1	1	—	
.github/workflows	1	1	—	
engine	56	55	列 opening 未发；漏 rules.py	
agents	5	5	—	
scripts	7	7	—	
tools	2	2	—	
web	1	1	—	
personas	17	17	—	
tests	45	45	35＋7＋3 ✓	
合计	146	145	−1	
缺失清单：
data/speech_rules.yaml（第 20 包清单列了未发）
engine/opening.py（README 列了未发）
web/templates/（第 1 包列了未发）
scripts/check_invariants.py（第 1 包列了未发）
docs/reviews/（声明未到，不编造）
tests/golden/、tests/cassettes/（声明首跑后录制）
双版本清单：见 V0-5（24 处）。并集≠到场全部文件：至少 4 个“列了未发”＋1 个“发了未列”（rules.py）＋24 个“同文件两版”。
零截断：各包均有标题＋进度行，未发现“同前/以下略/内容过长”禁句。
⑱ 报告存档
建议落盘：docs/reviews/v22.0-snap-007-终审报告.md（本报告全文）。本轮不写文件，由项目方按此路径存档。
附：待裁决项的我的裁定（不请裁决，直接给结论）
编号	事项	我的裁定	理由	
R-28-1	scenarios 定版	合并：以第 22 包 API 为准，load_scenarios 兼容 id/name，YAML 补 name 或代码读 id	第 22 包是 selfplay/web/test 的实际消费口径；第 6 包构造器与测试不兼容	
R-28-2	Event 契约	加 seq property（兼容测试，不改测试）	最小改动；id 仍是存储字段	
R-28-3	fold 结算键	加 settle 别名（或测试改用 deaths）	保持 fold 键集稳定，避免破坏其它消费者	
R-28-4	test_d2206 撤回	重开（R1 骨架先命中是真 bug）	check 按 REGISTRY 顺序执行，R1 必然先命中	
R-28-5	崩溃级核实	C-01 成立、C-02 驳回	见 ⑪-1 与括号计数	
R-28-6	返工粒度	整包重发（定版包＋受影响文件）	双版本太多，局部补丁无法消除装配歧义	
最终闸门：不放行。 先定版、再补缺件、再修崩溃级与契约错位，snap-008 复审。