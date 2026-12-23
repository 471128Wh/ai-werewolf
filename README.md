# AI 狼人杀（熟人局）v22.0-snap-007
> 版本行：代码 v22.0-snap-007｜任务书 v3.15｜基线：三份 snap-004 终极纯代码全量包（00–18 层，91 文件）＋M 组 10 件无源补齐＋Z 组 60 项＋S/A/R/X/D/W/E/C/N 63 项。
> 旧包全部作废（snap-004 1–8 包、snap-006 1/N–13/N、snap-005 全部）：不作为存档依据、不续接、不补课、不引用。本批从 snap-007第1包起全树重发，一条线到底，第29包为终包。
## 1. 一句话
12 座 AI 狼人杀：8 板配置化规则；严格状态层（55 键七域）；ports 依赖倒置（engine 零反向 import agents）；事件溯源（S22-03）；认知层（公共板→证据链→谎言账本→怀疑度→正反读法→派系/揭示）；学习层（硬规矩注册表→知识单元→多样性）；全树双轨开关（新路径默认关、旧路径默认走、对照测试在场）。
## 2. 快速开始
```bash
pip install -r requirements.txt # 或 requirements.lock（锁定版；首跑 pip freeze 核对后为准）
python scripts/smoke.py # 第四关：无 Key 冒烟（8 板多夜多昼结算链，fake decider）
python -m pytest tests/ -q # 第二关：顶层测试＋tests/contracts（7 文件）＋tests/chaos（3 文件）
python scripts/mutation_check.py # 第三关：45 条金丝雀（先全量基线绿，再逐突变）
python scripts/audit_keys.py # 第一关：55 键白名单审计
python tools/import_graph.py # 第二关半：导入图（无循环、无禁边）
python web/app.py # 玩：http://127.0.0.1:5000（人类固定 11 号）
```
无 Key 不调模型：未注入 key 时统一出口空串降级、冒烟走 fake decider（不装 openai）。
3. 配置（env；Q-40 strict：缺省与回退可观测）
变量	作用
AI_WW_API_KEY／AI_WW_BASE_URL／AI_WW_MODEL	全局 provider（缺模型 → FALLBACK_MODEL，fell=True 写 eval_meta.fallback_seats）
AI_WW_API_KEY_{seat}／AI_WW_BASE_URL_{seat}／AI_WW_MODEL_{seat}	座位级 provider（G-01：11 座可路由到不同 provider）
AI_WW_API_KEY_0	评审出口 seat 0
运行态文件（.gitignore 排除 data/*.json）：data/meta.json（跨局档案）、data/database.json（结构化库）、lessons.json、evolution.json、cassettes（录制开关默认关）。
4. 目录树（b73 口径计数）
168 文件（b73 口径：不含 docs/、data/、运行态与备份；不含交接文档 MANIFEST.md／HANDOFF.md；不含首跑录制件 tests/golden、tests/cassettes）
目录	文件数	内容
根	9	comm.py conftest.py requirements.txt requirements.lock pyproject.toml .bandit.yml radon.cfg .gitignore README.md（config.py 已按 Z-60 并入 config/init.py，根不再有 config.py）
config/	2	init.py（Z-60） seating.py
prompts/	1	core.md（竞技纪律宪法）
.github/workflows/	1	ci.yml（五关）
engine/	56	严格层 types/parse/schema/glog/private；state；评分 scoring/review；跨局 meta/database/learning；夜昼 night/day/settle/badge/badgeflow；ports；人设 persona/speech_rules；M 组 emotion/records/memory/recall/focus/aggregate；v22 新件 enums/actions/events/board/evidence/ledger/belief/logic/factions/reveal/wolfplan/lessons/rules_registry/diversity/timeline/replay/export/profiles/invariants/coach/counterfactual/debug/workshop/scenarios/cost/speech_pipeline/opening/judge/commentary/cassette/audit
agents/	5	prompts decisions persona llm reviewer
scripts/	7	postgame eval smoke mutation_check vulture_whitelist audit_keys selfplay
tools/	2	import_personas import_graph
web/	1	app.py（ROUTE_TABLE 见文件；DEBUG_ON 默认关＝无 /debug 路由）
personas/	17	schema.json relationships.yaml＋15 张卡
tests/	45	tests/ 36 文件（顶层：33 个 test_*.py＋conftest.py／util.py／fake_decider.py）＋contracts 7＋chaos 3
合计 9＋2＋1＋1＋56＋5＋7＋2＋1＋17＋45＝146。数字三处同源：README／docs/architecture.md／tests/test_structure.py（b73 机器核）。
5. 质量门禁与金丝雀
金丝雀：scripts/mutation_check.py，计数单源＝len(MUTATIONS)；README↔实数双向核（tests/test_structure.test_readme_canary_count_matches）；锚点逐条静态可解析（test_mutation_anchors_resolve）。
五关：字段审计（55 键）→ pytest（含 contracts/chaos）→ 导入图 → 金丝雀 → 无 Key 冒烟；bandit/radon/mypy/ruff/coverage/vulture 配置齐（.bandit.yml／radon.cfg／pyproject.toml），首跑期入关（ci.yml 注释步）。
测试架构：tests/contracts（契约测试，按 DoD 每项 ≥3 用例；定位器 api() 候选名全缺即 skip＝首跑地图"未验·待核"）＋tests/chaos（混沌：熔断／不变量／可复现）＋tests/golden（⏳ Q-31 首跑录制）＋tests/cassettes（⏳ R22-06 首跑录制）。
6. 双轨开关（默认关＝旧路径；开＝新路径＋对照测试）
SLIM（A22-03 动态区 6K）｜SSE_ON｜CF_ON（反事实）｜COACH_ON｜DEBUG_ON｜TALK_MODE=sequential｜RECORD/REPLAY｜JUDGE_ENABLED｜EVOLUTION_ENABLED｜ROUTING_ENABLED｜HOT_CACHE｜UNIFY_DIMS｜SLANG_GUARD｜TWO_STAGE｜PIPELINE_ON｜AUDIT_ON｜COMMENTARY_ON｜RULES_REGISTRY 启用｜CHAOS 注入（inject_fault）。全表见各文件头与 docs/architecture.md §开关。
7. 首跑地图（一段话；一律"已就位"，不标"已通过"）
M 组 10 件已补写就位：test_records/test_memory/test_recall/test_settle/test_badge/test_review/test_boards 由"收集即错"转可收集；test_persona 15 卡、test_c03 重问、test_white_knight_duel_fail_knight_dies（Z-61）、test_d0x/test_d07/test_database/test_e03（Z-52/Z-12 测试侧修正）预期转绿。首跑预期红（如实列）：①tests/contracts 中定位器 skip 项（events/actions/invariants/judge/commentary/profiles 等契约名待核——首跑按实际签名改候选名或转红）；②data/scenarios/*.yaml 不足 20 时 test_n2212_library_at_least_20 红；③45 条锚点中 Z-61 行注释字样若与 day.py 实际行不同则 test_mutation_anchors_resolve 红；④test_chaos_full_fake_game_zero_violations 若整局假决策对局触发任一不变量（I01–I10）红；⑤web 路由契约（timeline/replay/private_viz/compare/export）按实现字段差异可能红；⑥b73 口径 146 若与落盘树实数不符红（按 §4 目录表核对）；⑦test_g04 在 CI 设有 AI_WW_MODEL 时"未变→True"红（声明在案）；⑧engine 不 import agents／观察路由不进 prompt 的静态 grep 若被新件注释触达即红（audit.py 已改拼接 Z-62）。零信任四档：重验通过／重验通过·补测／重验不通过→修／未验·待核——见 docs/changelog.md。
8. 阅读清单（Z-06）＋重建说明＋受影响面
阅读顺序：README → docs/architecture.md（分层与接线）→ engine/types.py（55 键七域）→ engine/ports.py（五方法注入）→ agents/decisions.py（统一决策出口）→ agents/prompts.py（private_info 信息边界）→ engine/night.py／day.py／settle.py（结算链）→ 认知层 board→evidence→ledger→belief→logic→factions→reveal → 学习层 lessons→rules_registry→diversity → web/app.py。
重建说明：按 snap-007第1包两列清单（路径｜包号）取各包全文落盘即得本树；第29包为终包；缺一包＝存档不完整。
受影响面（v22 接线点）：night（事件/计划/画像依据）、day（投票分层/两阶段/证据闸）、settle（事件）、prompts（公共板/证据/读法/二层/派系/前缀缓存/SLIM）、decisions（结构化输出/两阶段/路由 trace）、persona（CardStore/开场白库/演化）、meta/database（Repo/UoW/dims 合一）、llm（熔断/账本/路由/L-2）、web（时间线/SSE/回放/对比/导出/档案/成本/规则/教练/场景/评分/工坊）。
9. 版本取舍与声明
覆盖批三件（day/decisions/prompts）以包 10/14 为底本；config/comm/seating 以第 07 层为底本；config.py 并入 config/init.py（Z-60：import config 与 from config import seating 同时可用）。README/docs（19 层）未到——本 README 与 docs/ 为 v22 补写，数字按补齐后实数；docs/reviews/ 审计报告未到，不编造。精简线成果：docs/index-01/（有；不适用项逐文件一行理由见其 README）。
