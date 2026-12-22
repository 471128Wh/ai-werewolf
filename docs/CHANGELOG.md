# 变更日志（每版追加；"删除"必须显式写出）

## v18.5（2026-12-19，质量批：验证基础设施加固＋smoke 基线恢复）

- 新增 tests/test_structure.py（白名单唯一新测试文件，三块分区）：
  ① AST 结构断言：settled.append 宿主语句不在任何 if 块内＋全文件恰 1 处
     （P0-2 类问题永久免疫；ast.parse 只产语法树，与缩进无关）
  ② README 金丝雀条数与 len(MUTATIONS) 机器核对（防文档漂移）
  ③ None 契约测试 4 条：lvp / mvp_note / lvp_note / knife_txt
- 类型标注（引号标注，运行期不求值——零行为变化）：
  settle.settle_chain / aggregate.finalize / review.render_report /
  night._witch_action（任务书写 review.finalize，实际 finalize 在
  engine/aggregate.py，按 aggregate 条款落地）
- 恢复 scripts/smoke_nokey.py 至 v18.1 批次 D 原档主流程
  （install_fake 注入 / os.environ.pop 双保险 / assert 语义断言）
  ＋保留 witch 键——观察项 1（P3）闭合；基线声称已更正
- README：金丝雀条数机器核对说明一行
- 纪律新增：证据纪律 V7（缩进证据以行号/· 标注为主）；
  基线声称纪律（"其余逐字不变"须附原档出处）
- 注：纯迭代交付，本批测试与四关均未实跑——
  价值是可执行的不变量规格＋首跑保护

## v18.3-补交（2026-12-19，闭合 M2：金丝雀可验证化）

- 金丝雀改 b 方案：settled.append 条目锚点改为行内子串
  "settled.append((p, e))" → "pass # settled 不收人（P0-2 回归兜底）"
  （不含前导空格——粘贴通道不可塌陷，变异与前导空格无关），
  MUTATIONS 总数 28 不变
- smoke fake_decide 补 witch 键（女巫分支显式覆盖，行为与默认值等价）
- README 金丝雀 27→28 条
- 注：该批交付的 smoke_nokey.py 主体后被观察项 1 裁定为三处回退
  （直连注入替代 install_fake / 缺 os.environ.pop / 缺 assert），
  已由 v18.5 R4 恢复——v18.5 版为准

## v18.3（2026-12-19，返工批：P0-2 重修＋审计新发现修复）

- R1 重修 P0-2：settled.append 真正移出 if p.alive 块（与 if 同级）
  ——首夜遗言制与 on_night_deaths 对夜死者恢复生效
  （v18.2 首修缩进未移出，本批返工）
- R2 复盘评审准确率分母按实际奖项数（LVP 空缺不再硬扣 1/3）
- R3 复盘报告 LVP 空缺优先显示 lvp_note
- R4 女巫提示 knife=None 不再显示"None号"（human/AI 两提示同改）
- R5 回归测试 3 条（两放逐不串档 / LVP 单票不生效 / PK 票不进行言核对）
  ＋缩进金丝雀 1 条（后于补交批改 b 方案）
- R6 自检纪律：每行"结论＋验证方法"，无验证方法视为未验

## v18.2（2026-12-19，审阅修复批：11 项全修）

- P0-1 竞选发言情绪标注时序（append 之后＋human 保护）；
  P0-2 夜死者收进 settled（首修，v18.3 返工后真正生效）
- P0-3 恩怨持有者过滤（多放逐局不串档）；P2-2 发言解析剥壳重试；
  P3-2 反对者判定修正；P3-3 客户端复合缓存键
- P1-2 夜间顺序源码断言；P1-3 狼侧字面量常量化 10 处；
  P1-4 LVP ≥2 票门槛（lvp_note）；P2-1 言行核对只比每日首轮放逐；
  P2-4 女巫用药记录进提示词
- 撤销项确认不动：_get_client 保留（review 在调用）、偏置下限不修、
  退水者投票权挂起

## v18.1（2026-12-19，批次 D：工程底座）

- agents/llm.py：多 provider 注册表＋重试/指数退避＋health_check＋惰性 import
- engine/ports.py：依赖倒置（ask_*/tag_*/store_*，install_fake 假决策器注入）
- per-seat 模型路由（AI_WW_MODEL_{seat}）；P2-NEW-2 回退可观测
  （eval_meta.fallback_seats）
- P0-6 定案方案 B：狼队协商失败→逐狼独立决策兜底；
  VERIFY-1 警选三终态定案
- decision_log 进 eval_meta；web 线程兜底；删除未用 MAX_SPEECH
- mutation_check day.py 锚点同步

## v18.0（2026-12-19，全量装配：批次 1–6＋v17.1–v17.4 合并）

- 45 文件装配（单条权威版存 docs/batches/v18.0-装配全量.md）
- 6 处真修复：跨局记忆生产链接线（run_game 开局 apply_meta）；
  局终 record_game 三路径；postgame --archive 存档转换；
  recall.absorb 进 eval；test_review 按合并金丝雀重建
- 环境：Python ≥ 3.10（slots=True）

## 观察项 1 裁定 —— smoke 基线三处回退确认，立 P3

- **裁定**：调取批次 D 原档（docs/batches/v18.1-批次D.md）与补交批交付版逐字比对，三处出入**全部确认为回退**：① 注入方式（install_fake → decisions.ai_decide 直连 monkeypatch）；② os.environ.pop 双保险丢失；③ assert 胜负语义断言丢失（print 无条件执行，第四关对非法胜负照样亮绿）。
- **定级**：P3（基线声称"其余逐字不变"失实＋双保险丢失＋语义断言丢失）。
- **根因推测**（待建构确认，不作定论）：交付版形态与批次 D 之前的旧版一致，推测凭记忆重构而非复制原档。
- **处置**：观察项 1 关闭；修复排期 **v18.5 R4（必修）**——恢复 install_fake＋env-pop＋assert，保留补交批 R2 的 witch 键。
- **教训入纪律**："逐字不变"类声称必须附原档出处（文件名＋比对方法）。

## v18.3-补交批审阅 —— M2 闭合，v18.3 全案静态闭合

- **判定**：M2 闭合。b 方案金丝雀四元素逐字通过、总数 28（替换式、旧条目零残留）、settle.py 子串行数＝1、击杀推演成立——V1–V8 全过，无新增缺陷级问题（P0–P3 均无）。
- **里程碑**：v18.3 全案静态闭合——三个历史 P0 全清、修复链 22 项全部落地，纯迭代阶段静态工作收口。
- **V7 裁定**：repr 塌陷不立 P3（· 标注已兜住）；纪律条款修订——双写第二元素改为 · 标注/行号必选，repr 仅可选辅助。
- **观察项 1（待裁定）**：smoke 基线声称"其余逐字不变"与 v18.1 审阅记录有三处出入（注入方式／env-pop 双保险／收尾方式），功能等价、不阻塞闭合；需调批次 D 原档裁定，若确为回退则立 P3 并在 v18.5 恢复。
- **四关**：仍为静态推演（audit/pytest/mutation 28/28/smoke 均绿为预测），首跑待跑。
- **下一步**：质量批 v18.5（Q1/Q3/Q4＋观察项 1 裁定，静态验收）；EXP-1 排 v19.0 第二批（项目主人已裁决选项 B，审阅建议②③不采纳）。

## v18.3-补交 —— 金丝雀 b 方案替换，M2 静态闭合

- **判定**：补交批静态通过。金丝雀条目改为 b 方案（锚点 `settled.append((p, e))` 为行内子串、不含前导空格），总数保持 28；击杀推演成立（pass 替换 → settled 恒空 → test_settle 两条红）。
- **同步修复**：smoke fake_decide 补 `"witch": "不用"`（行为等价、覆盖可核验）；README 两处 27→28；证据纪律条款入自检。
- **四关预测修正**：mutation 从"27 确认＋1 待定"改为 **28/28（静态可验）**；audit/pytest/smoke 维持绿（smoke 无夜死，R1 路径靠 pytest）。
- **新发现**：P3×1——repr 双写不防粘贴塌陷（R1 自检 repr 显示 1 空格、与声称 8 矛盾）；纪律条款建议改为 · 标注或行号定位。
- **遗留**：smoke 夜死覆盖边界、女巫用药执行分支覆盖，并入已知开放项。
- **下一步**：审阅 AI 确认 M2 闭合 → 质量批 v18.5（AST 结构断言／锚点 AST 化／文档自派生／类型标注）→ 功能批 v19.0。

## v18.3-审阅 —— 返工批 6 项：有条件通过

- **判定**：有条件通过。R1 静态确认修好（P0-2 闭合，缩进 8/8/12/12）；R2/R3/R4/R6 通过；R5 三条回归测试通过，缩进金丝雀无法静态验证（粘贴通道塌陷，待重交后首跑仲裁）。
- **里程碑**：P0-2 闭合后，项目三个历史 P0 全部清零。
- **新发现**：P3×3（README 金丝雀数过时 27→28 / smoke 缺 witch 键 / 数缩进证据不可自证）＋ 2 项不立项记录＋ 1 项转已知开放项（settle_chain 重复投递）。
- **体验基线复测**：24/40（第 15 项"结算正确"如预期升分 1→2；第 18 项"复盘价值"有理由地维持 1 分；其余 18 项与基线一致，无外溢）。
- **四关预测修正**：audit 绿 / pytest 绿 / mutation **27 确认＋1 待定**（原报 28/28 不能静态确认）/ smoke 绿。
- **后续动作**：补交批任务书已发建构 AI——金丝雀条目改用无空白依赖锚点（b 方案），同批补 smoke witch 键＋README 同步＋证据纪律升级；质量批 v18.5 立项（AST 结构化金丝雀等）。

## v17.2 批次 B（记忆闭环）
- 新增：engine/recall.py（render_beliefs/update_beliefs/claims_of/
  claims_table/fact_check/absorb）
- 新增：接线 4 处（day._speech_round / prompts.private_info /
  decisions._parse_speech / decisions.ai_speech）
- 新增：tests/test_recall.py 3 个；金丝雀 +3（共 16 条）
- 修复：无
- 删除：无

## v17.1 批次 A（先让它真能跑一局）
- 修复：P0-1（4 处）、P0-2（2 处）、P0-5（变异器重建+三加固+元金丝雀）、
  P0-6（协商兜底+天数上限）、P0-10（render_report 接线+存档转换）、
  P1-1~6、T1
- 新增：tests/test_rules.py（12 个规则锁死测试）、scripts/smoke_nokey.py
- 删除：无

## 文件系统建设（2026-12-19）
- 新增：docs 记忆系统 9 文件（HANDOFF / RULES / CONSTITUTION / ASSETS /
  CHANGELOG / REVIEW-CHECKLIST / 指令模板 / 选手提示词 / ARCHITECTURE）
  + 原件备份文件夹 + batches 交付存档文件夹
- 新增：提示词精简整合版 v1.1（6.9 万字→约 1.1 万字，仅覆盖 8 板，
  保留注入防御补丁）
- 新增：封板原文校验产出 P1-8（女巫不可自救未实现）、P2-NEW（夜间顺序不符）
- 新增：偏置分层决策定稿（跨局恩怨封顶 6；局内判断 [3,7]），
  写入 CONSTITUTION.md 边界表
- 新增：ARCHITECTURE.md 接口契约速查（STATE_KEYS 全集 23 键、
  角色集合、双轨制访问规则）；config/types 审阅产出 A-1~A-5
  （per-seat 路由缺口 / mech 板错位 / PERSONAS 混装 / 命名地雷 /
  警徽键位已备）
- 修复：精简版机械狼学习时序（学习枪当夜起）；assets 特殊角色清单
  （去乌鸦、补全 10 角色）；补 5 处角色封板细节
- 删除：无（完整版提示词保留于 原件\ 备查）

## v17.0 重建版
- 新增：严格状态层 types.py、同行评审复盘系统、方向锁死测试
- 修复：无（首版）
- 删除（重建中流失，待回填）：提示词语料 2.5 万字、8 板→2 板、12 角色→7、
  警徽流、机械狼学习技能、agents/llm.py、ports.py、focus.py、事实核查、decision_log
