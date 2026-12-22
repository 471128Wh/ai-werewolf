snap-004 预审报告（对照任务书 v2.6）
审核对象：snap-004 全量包 1–16（包 1–10 以你上一轮上传的存档为据，包 11–16 以本轮为据）。
审核标准：任务书 v2.6 全文。
方法：纯静态审阅；每条判断附包号文件；看不到原文的标“待核”。
一、总判定
未完成，不能放行；返工后可过。
板块	判定	依据	
返工 7 项	✅ 完成	77 代码与测试在场，静态推演成立	
顺手修 13 项	✅ 完成	1313 在场（least_recent 以 seating 相位替代，口径已声明）	
功能 21 项	⚠️ 18 项在场，3 项有缺陷	D-07 未接线；D-04“保票”口径错；D-06 接线因 seating 路径冲突不可导入	
Q-15 全量包	❌ 未闭合	去重后约 8999 文件，10 个基线文件全文未见	
Q-16 缺文件即停	⚠️ 时序未执行	包 1–15 按 v2.5 建构，无每层清点记录；仅包 16 补一次	
验收“预期必红 0”	❌ 不成立	静态可判必红 ≥3 条，另有 1 处导入冲突可能使测试收集失败	
本批值得肯定：X-09（ports 无 install(decisions)，真实对局首个决策即崩）为建构 AI 独立发现并修复；包 16 自查出包 10 人类路径三处 UnboundLocalError；每包 ≤12 文件、维护提醒在场；“交叉核对先报后修”执行到位。
二、逐项对照
返工 7 项
#	项	证据	判定	
1	B-91	包 1 day.py _sheriff_election：if not resume and not _election_speeches(...)；包 14 test_b74_resume_day_no_speech	✅	
2	window_24	包 14 test_speech_context：断言“第6条”	✅	
3	self_vote_allowed	包 14 test_review：_dims(1, [1, 2, 3])	✅	
4	b73 口径 A	包 14 test_structure skip 集含 MANIFESTHANDOFF；终版 README 未注明“不含交接文档”，改为移除断言	⚠️ 口径偏差（P3-17）	
5	B-87	包 1 三文件注解；包 14 test_b87_annotations_present	✅	
6	B-92	包 14 test_review docstring“基线 12 例＋追加 6 例”	✅	
7	B-83	包 1 未验证声明含 Q-04 估算	✅	
可选	P-03	包 14 test_p03_take_target_parsed	✅	
顺手修 13 项
#	项	证据	判定	
1	X-01	包 2 decisions.py；包 14 test_x01	✅	
2	X-02	包 4 private.py _fear_told	✅	
3	S-01	包 2 smoke.py  config.MAX_GAME_DAYS；包 14 test_s01	✅	
4	PK-1	包 1 day.py PK 发言先于重投；test_f01 断言“警长PK”标签	✅	
5	X-03	包 2 emotion.py；包 13 test_x03	✅	
6	X-05	包 2 decisions.py；包 14 test_x05	✅	
7	X-06	包 211 postgame 传 meta；包 14 test_x06	✅	
8	人类输入对称化	包 1 day.py 四处重问×3	✅（无专项测试，P3-20）	
9	B-3	包 1 parse.py；包 13 test_b3	✅	
10	least_recent	包 11 meta.record_game 写 appearances；轮换改 seating 相位（无消费者，已声明）	✅ 口径已声明	
11	farewell 硬编码	包 5 decisions.py 读实况	✅	
12	eval n=0／postgame 无 key	包 11 eval.py、postgame.py	✅	
13	test_v02	包 13 test_emotion 按身份分支	✅	
功能 21 项
ID	证据	判定	
A-04	包 4 engineprivate.py；包 5 prompts 接入；X-02B-7 经注册表	✅（无专属测试文件，P3-20）	
A-05	包 4 engineschema.py；写点 day（包 5）、night._pick_target（包 16）	✅（专项用例 2 例，P3-20）	
A-06	包 4 ports sink；包 5 review 取 sink；包 11 三入口注入；test_a06	✅	
B-01	包 11 webapp.py private observe apiobserve；test_observe 4 例（含静态 grep）	✅	
B-02	包 10 day.py 去 [60]；night 黑板全文；apilog 全量	✅ 功能；❌ test_b02 必红（P1-5）	
C-01	包 1016 night.py _night_talk 3 轮＋画像依据＋G-03 knife 快照；test_c01 5 例＋test_night 2 例	✅（D-05 校验缩进待核，P2-8）	
D-01	包 10 prompts _tactic_line＋night d01 提示；test_d03 含女巫块	⚠️ 提示层在场；“女巫局 ≥1 次用药博弈”行为层静态不可证（P2-14）	
D-02	包 10 decisions.strategy_desc 进 prompt；test_d02	⚠️ 同上，“刀口一致率提升”待首跑	
D-03	包 10 prompts 留验；包 16 seer extra_task 留验	✅	
D-04	包 10 day.py _vote_layer 写 vote_layers；test_d04 两例	❌ “保票”口径错＋test_d04_three_vote_layers 必红（P1-4）	
D-05	包 6 speech_rules＋data 3 YAML；包 8 _polish_speech ⓪ 校验；包 10 few-shot、法官台词 5 处	✅（CC 11 超 Q-04，P2-12；runup遗言台词未接，已声明）	
D-06	包 679 15 张卡＋schema＋relationships＋persona.py＋seating.py；包 8 stateprompts 接线；test_persona 11 例	❌ 两处结构性问题：configseating.py 与 config.py 同名（P1-1）；agentspersona.py 路径不符（P1-2）	
D-07	包 1011 badgeflow.py targetsbadge_flow；test_d07 8 例	❌ 无任何调用点（P1-3）；变体测试名义化；memory._claim_index 待核（P2-10）	
E-01	包 9 scoring 四维＋九维；review 四维明细；包 16 invalid_targets 写点；test_scoring 8 例；金丝雀 2 条	✅（“模板化程度”指标未见明确实现，P2-13）	
E-02	包 9 database.py；包 10 _knife_basis；包 11 三入口入库；test_database 6 例	✅	
E-03	包 11 learning.py＋familiar_block 接线；test_e03 7 例	✅（vote_weights 无消费者、两套档案未合并，均已声明）	
F-01	包 4 types 55 键；包 5 _can_vote_sheriff；test_f01 3 例	✅	
G-01	包 12 config.resolve_provider 四级优先级；llm 三出口；test_config	✅	
G-02	包 11 pyproject.toml＋vulture 白名单	✅（radonvulture 是否读 pyproject 待首跑，已声明）	
G-03	包 4 glog.py；写点 decidespeechvoteknife；test_glog 5 例	✅	
G-04	包 12 MODEL_ROUTER 快照化＋router_matches_runtime；test_g04	✅	
Q-01~Q-16
#	判定	说明	
Q-01	⚠️ 待抽查	抽样有注解；mypy 配置在场	
Q-02	✅	抽样 ≤50 行	
Q-03	✅	day ≈425、night 393	
Q-04	❌	_polish_speech 11（P2-12）	
Q-05	✅	抽样 docstring 含输入输出异常	
Q-06	⚠️	A-04A-05A-06 专项用例各不足 3；人类输入对称化无专项（P3-20）	
Q-07	✅	无裸 except；except Exception 均 noqa	
Q-08	✅	抽样走白名单	
Q-09	⚠️	persona.render_block tail 未使用（P3-19）	
Q-10	✅	ruff 配置在场	
Q-11	✅	engine 不反向 import agents	
Q-12	✅	新功能均有 FakeDecider 零 LLM 测试	
Q-13	✅	自查声明在场	
Q-14	✅	新增两键登记，55 键	
Q-15	❌	8999，缺 10 文件（P1-7）	
Q-16	⚠️	时序未执行；终包需补记录（P2-15）	
三、问题清单
P1（阻塞）
#	问题	证据	修法	
1	configseating.py 与根 config.py 同名冲突	包 8 state.py、包 13 test_state、包 15 test_persona 均 from config import seating；包 12 READMEarchitecture 写 configseating.py。无 config__init__.py 时导入失败；有则遮蔽根模块，全树 config. 失效	移至 engineseating.py（或根 seating.py），改 3 处 import＋2 处文档；任务书 §7.2 路径同步	
2	agentspersona.py 路径不符	包 6 发在 promptspersona.py；包 8 prompts.py、包 10 decisions.py 均 from agents import persona；包 12 README 列 agents（5）含 persona	移至 agentspersona.py 重发	
3	D-07 未接线	badgeflow.badge_flow 在 nightdaypromptsdecisions 无调用点（包 101116）	在预言家跳身份的发言遗言路径接入，并补流程级测试；五类变体需构造对应局面	
4	D-04“保票”口径错＋测试必红	day._vote_layer 第三分支对 intent 不在候选者返回“保票”；test_d04 对无 intent 的 7 号断言“保票”，代码路径必返“归票”	按任务书重定义“保票”（保护被投者），同步测试	
5	test_b02 必红	603 字发言经 soft_truncate(600) 截掉“结尾。”	测试改用 ≤600 字（B-02 范围是 ui_log [60]），或裁定 SPEECH_SOFT_CAP 口径	
6	test_d06 必红	seat_persona(11, 3, human_seat=None)：(3+3)%4=2 → qingyan，断言 xiaodou	测试改 game_no=1 或修相位预期	
7	Q-15 缺 10 个基线文件全文	enginememory.py、focus.py、recall.py、settle.py、badge.py、aggregate.py、records.py；agentsreviewer.py；scriptsaudit_keys.py；agentspersona.py（见 #2）	补发一包（≤12 文件）	
P2（需裁定待核）
#	问题	
8	_night_talk 末尾 D-05 校验缩进——自报只覆盖每轮最后一只狼；存档视图缩进不可靠，需对实际文件核	
9	包 7 小柴卡文本损坏：relationship_to_humancore_identitypersonality_core 含“中国台湾（…）（…）”嵌套重复括注，未重发修正	
10	badgeflow 猎人分支引用 memory._claim_index，memory.py 全文不在场，无法确认存在	
11	webapp.py _run 先 record_game(GAME) 再 record_game(GAME, result)——若 database 指纹守卫先于 dims 写入，第二次被跳过，画像拿不到 hard_dims；需对照包 9 database.py	
12	_polish_speech 圈复杂度 11  Q-04，未拆	
13	E-01“模板化程度”指标未见明确实现	
14	D-01D-02 行为层验收（女巫局 ≥1 次用药博弈、刀口一致率提升）静态不可证，留首跑	
15	Q-16 每层所需文件清单记录缺失（包 1–15 按 v2.5）；且对 10 个缺文件未发文件请求单即宣告闭合	
P3（口径卫生）
#	问题	
16	版本行：包 11–15、README、changelog 仍写“任务书 v2.5”，需同步 v2.6	
17	返工 4 要求 README 注明“不含交接文档”，终版未注明，改为移除断言——需项目方确认	
18	审计 X-07X-08 条目内容为推断（window_24self_vote），待项目方确认	
19	persona.render_block tail 死变量（Q-09）	
20	Q-06 专项用例不足：A-04 无专属测试文件，A-05 2 例，A-06 sink 1 例；人类输入对称化无专项	
21	法官台词 runup遗言未接；B-01“时间线浏览”仅为快照顺序（均已声明）	
22	architecture §2 把 knife_second 同时列在 night 域与 wolf 域	
23	已声明口径备查：_REVIEW_META 未并入 g eval_meta；vote_weights 无消费者；两套档案未合并；b73 排除 data.yaml 资产	
四、验收标准（任务书十三）对照
关	判定	
audit	⚠️ audit_keys.py 全文不在场；55 键一致	
pytest	❌ 文件 35 齐全，但预期必红 ≥3（#4#5#6）＋导入冲突（#1）	
mutation	✅ 44 锚点＋锚点可解析测试＋E-04 守卫在场	
smoke	✅ 脚本、走到投票断言、S-01 已修	
声明	⚠️ 未运行声明诚实；Q-16 记录仅包 16 一次	
交付形态	❌ 8999；⏳ 标注、零截断、≤12包、一批一次合规；未编造缺文件 ✓	
五、请审阅 AI 执行的核对
核实 #1、#2 的实际落盘路径与导入结果。
核实 #3 调用点、#4 口径与测试、#5#6 实际红绿。
对照包 9 database.py 核 #11；对照实际 night.py 核 #8；核 memory._claim_index（#10）。
要求补发 #7 的 10 个文件后复审 Q-15。
裁定 #15（Q-16 追溯口径）、#17、#18。
放行意见建议：“不能过——返工后可过”，返工范围即 P1 七项＋P2 可修项。
如需整体转交，我可以把本报告放进一个代码块。