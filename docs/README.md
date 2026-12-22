# AI狼人杀 v21.0（功能批终版：快照 v21.0-snap-004）

11 个 AI + 1 个真人的 12 人局狼人杀（人类固定 11 号位，可发言/投票/上警/当选/接警徽）。

v21.0 = v20.1（封板 v2.4 对齐）＋阶段 0 清障与结构地基（snap-003）＋阶段 0 审计返工 7 项＋功能批 21 项
（A-04/05/06、B-01/02、C-01、D-01~07、E-01~03、F-01、G-01~04）＋顺手修 13 项——一次交付（R-21-6，任务书 v2.5）。

规则依据：封板规则文档 v2.5（G-9 读法 B 已定）。

**本版让 AI"像人"**：15 张人设常驻注入＋关系网（D-06）、三段式发言骨架与禁忌校验（D-05）、狼队夜聊多轮自由对话（C-01）、投票策略分层与用药博弈（D-01/04）、警徽流目标由数据库画像推导（D-07）、九维硬指标 9/9 真算（E-01）、结构化数据库与画像（E-02）、复盘结果回流改变下一局行为（E-03）。人类拥有"玩家＋观察者"双身份（R-21-7）。

## 快速开始
1. 安装依赖：`pip install -r requirements.txt`（Python ≥ 3.10；含 pyyaml）
2. 设置密钥：`AI_WW_API_KEY`（可选 per-seat provider：`AI_WW_MODEL_{seat}`／`AI_WW_BASE_URL_{seat}`／`AI_WW_API_KEY_{seat}`——G-01）
3. 玩一局：`python web/app.py` → http://127.0.0.1:5000 ；`/private` 我的私密面板（查验/信念/刀口随时可看）；`/observe` 观察面板（上帝视角：全部 AI 会话原文、决策依据、状态快照、夜聊全文——默认全开、只读）
4. 跑评测：`python scripts/eval.py 24`；复盘一局：`python scripts/postgame.py --play`
5. 人设导入：`python tools/import_personas.py ai人设.txt --check`（schema 校验，不落盘）

## 验证四关（每次大改后必跑；前三关不需要 API key）

    python scripts/audit_keys.py # 第一关 字段真：状态键白名单 55 键（含 del/pop/setdefault 审计）
    python -m pytest tests/ -q # 第二关 行为真：tests/ 35 文件
    python scripts/mutation_check.py # 第三关 测试真：44 条金丝雀必须全击杀（先全量绿再逐突变）
    python scripts/smoke.py # 第四关 主链真：假决策器 8 板多夜多昼（含守墓人验尸链；至少一次走到放逐投票）

四关当前状态：**纯迭代未运行**（无执行环境）——脚本齐备＋静态推演；v22 首跑为准。

工程配置（G-02）：pyproject.toml（ruff／mypy／coverage／radon／vulture 配置段）＋ scripts/vulture_whitelist.py；配置齐备、未实跑。

## 目录（99 文件 + docs 3；b73 口径：不含 docs/、data/、运行态与备份）
- engine/（25）types/state/meta/emotion/memory/focus/recall/night/day/settle/badge/scoring/aggregate/review/ports/parse/records ＋ schema（A-05）／private（A-04 注册表）／glog（G-03 结构化日志）／speech_rules（D-05）／persona（D-06）／database（E-02）／learning（E-03）／badgeflow（D-07）
- agents/（5）decisions（多模型路由＋生成即记忆＋策略 desc 进 prompt）、prompts（预算制渲染＋注入防线＋战术块）、reviewer、llm（per-seat provider 路由）、persona（人设渲染＋few-shot＋输出层守卫）
- scripts/（6）audit_keys、eval、postgame、mutation_check（44 条金丝雀）、smoke、vulture_whitelist
- tools/（1）import_personas（ai人设.txt → personas/*.yaml）
- web/（1）Flask 界面（对局＋私密面板＋观察面板＋全文日志）
- tests/（35）conftest/util/fake_decider ＋ 32 个 test_*.py（含 test_f01／test_glog／test_speech_rules／test_persona／test_scoring／test_database／test_c01／test_d0x／test_d07／test_e03／test_observe／test_config）
- personas/（17）15 张人设卡 YAML＋schema.json＋relationships.yaml（座位：config/seating.py）
- data/（提交资产 3，b73 口径不计）：judge_lines.yaml／speech_rules.yaml／speech_examples.yaml；database.json/meta.json 为运行态
- prompts/（1）竞技纪律 core.md；.github/workflows/ci.yml（1）；根 7：config、comm、conftest、README、requirements、.gitignore、pyproject
- docs/ ARCHITECTURE/ASSETS/CHANGELOG ＋ reviews/（阶段 0 审计报告归档）

## 规则裁决记录（代码与封板文档 v2.5）
- **双爆两日流程（G-7·裁决 8）**：第一爆中断竞选、保存上警信息、警徽不流失；Day2 恢复继续（不重复警上发言，B-91 守卫）；第二爆取消竞选、吞警徽；两爆不同天；局级状态 election_state：pending/interrupted/cancelled/done
- **退水者投票权（F-01·G-9 读法 B）**：首轮只有从未上警者有票；PK 除对决台名单外都有票（含退水者与首轮投票者）；状态键 ever_ran_for_sheriff／pk_candidates
- **竞选 PK 时序（PK-1）**：平票 → PK 发言 → 重投；唯一当选者不再多发一次
- **夜间顺序（G-2）**：板 1–5/7/8 梦魇→守卫→石像鬼→狼刀→预言家→女巫；板 6 摄梦→狼刀→女巫→预言家
- **守墓人 v2.4**：夜间查上一个白天被公投放逐者，仅阵营；Night1 无信息、不回溯、死后不获
- **梦魇阻断（G-10）**：仅预言家/女巫/守卫/狼人可被恐惧；守墓人/石像鬼/摄梦人/通灵师/机械狼与梦魇永不同板
- **女巫被恐惧**：仍知刀口（有解药时）——night_log"刀口告知"；当夜不可用药；无解药不泄刀口
- **预言家 vs 机械狼**：机械狼永远验出"狼人"；石像鬼/通灵师显示真实底牌；机械狼学习查验结果对其本人可见（B-7）
- **白痴翻牌**：免死＋翻牌发言＋失去投票权＋必须移交或撕毁警徽；**屠城条款**已删；**白狼王**不可带走自己；**暗牌制**
- **否定统一（P-02/B-68）**：不自爆／不上／不退／不决斗X号／不毒X号／不带走·不带X号／不移交X号／不同意刀X号／第九家族——全树经 engine.parse.is_negated(text, verb)／negates(text, verb)／parse_seat 否定拒绝；B-3：动词在场优先取其目标
- **人类输入对称化**：上警/退水/警长票/归票人类路径重问×3（对齐放逐投票）

## 评审与注入通道（C-06＋P-05＋A-06＋X-09）
engine 不反向 import agents：生产入口（postgame/eval/web）必须 `ports.install(decisions)`（X-09：此前缺失致真实对局首个决策即崩）并装 `ports.install_review(lambda kind, messages: llm.ask_messages(messages, meta=…), reviewer.ask_ballot, sink=meta.write_review_to_meta)`——ask(kind, messages) 两参契约、messages 为 list；sink 回写跨局档案（未注入则跳过）。未注入则复盘返回 ok:False"评审通道未注入"。

## 人设与座位（D-06）
人类固定 11 号；锁定 7 席（豆姐 1／小肥鱼 4／小G娘 6／大肥鱼 7／小克 8／小柴 10／克姐 12）；可换 4 席（2 哈基米·麦麦／3 千问·小奇／5 小欧·文心／9 清言·小豆）——每局恰好一个候补上场，每 4 局四个候补各上场一次（相位按跨局 games_total）。人设卡常驻＋行为层 ≤1200 字/人；AI 属性守卫三层（提示词铁律句／输出层科技词重写／加载时扫描报错）；关系网 AI↔AI 必须双向声明（不对称即报错）。社区名永不渲染。

## v21.0 功能批摘要（snap-004）
- **A 组**：A-04 私密信息注册表（engine/private.py）；A-05 行动/状态 schema（engine/schema.py，非法输入记 schema_reject 事件）；A-06 review 依赖倒置（sink 注入）
- **B 组**：B-01 私密面板＋观察面板（只读、不进 prompt、AI 不知被观察）；B-02 发言/夜聊/日志全文显示
- **C-01**：狼队夜聊 ≥3 轮自由对话（引用前文＋刀口依据＝夜聊协商＋E-02 画像；禁止随机刀/座位概率刀）；G-03 knife 快照
- **D 组**：D-01 用药博弈提示；D-02 策略 desc 进 prompt；D-03 留验/用药节奏；D-04 归票/冲票/保票分层（eval_meta.vote_layers）；D-05 三段式骨架＋禁忌＋法官台词＋few-shot；D-06 15 张人设；D-07 警徽流（查杀→logic 高／金水→lead 高／双预言家→后置位／女巫→嫌疑度／猎人→声明者；11 号可接警徽；无口信）
- **E 组**：E-01 九维 9/9 真算（四维纯函数、缺数据→50、clamp；四维明细进报告）；E-02 database.py（入库／相似局面／画像／失误库／分库样例）；E-03 learning.py（跨局提示＋速度控制／战术提炼／对手建模／投票权重值／局内提醒）经 familiar_block 接线
- **F-01** 退水者投票权；**G 组**：G-01 per-seat provider；G-02 工程配置；G-03 结构化日志＋快照；G-04 MODEL_ROUTER 快照化
- **顺手修**：X-01/X-03/X-05/X-06、S-01、PK-1、B-3、appearances、farewell/eval n=0/postgame 无 key；X-02 恐惧条目对 AI 渲染

## 版本
v21.0 = v20.1 ＋ snap-003（阶段 0）＋ snap-004（审计返工＋功能批）；44 条金丝雀锚点随结构迁移（day 6／night 9／settle 4／badge 1／scoring 2／其余 22），README 条数与 len(MUTATIONS) 双向机器核。纯迭代未运行——四关首跑移 v22+。
