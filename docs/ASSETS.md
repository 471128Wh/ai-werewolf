# ASSETS — 必须存在的资产清单（回填一项打一个勾）

> 勾选口径：仅当对应代码已在权威底版（v18.5）中、且能在交付存档里指到
> 具体文件/函数时才勾；部分完成一律不勾，括号内注明已具备部分。

## 提示词资产（AI 水平的最大杠杆）

- [x] 提示词精简整合版 v1.1（docs/选手提示词.md，覆盖 8 板，含注入防御补丁）
- [ ] prompts/core.md（竞技宪法，批次 6 未交付）
- [ ] prompts/frameworks/（历史 9 框架约 2.5 万字：发言结构/归票纪律/狼队战术…）
- [ ] prompts/roles/（16 角色专属打法，先补现有 7 角色）
- [ ] engine/focus.py（发言任务生成器，反公式化）

## 规则机制（对照封板文档）

- [ ] 警徽系统：1.5 票权 / 徽章传递 / 竞选发言退选 PK
      （1.5 票权已具备；徽章传递缺——警长死徽章直接消失，即 EXP-4；
        竞选退选部分具备，退水者投票权为宪法级挂起项 P2-3）
- [x] 遗言资格：首夜死有遗言，此后夜死无
      （v18.3 R1 修 P0-2 后真正生效；tests/test_structure.py AST 断言锁死）
- [x] 平票放逐 PK（发言后重投）
      （v18.2 P2-1 言行核对只比每日首轮放逐票、PK 轮不覆盖；
        v18.3 R5 回归测试含 PK 票）
- [ ] 抑制表全量（毒死抑制枪 ✅ v17.1；黑名单→白名单化见 R-NEW-2）
- [ ] 第四条硬约束（枪链中胜负判定穿插）
- [ ] 发言顺序规则（警长定序/死者锚点）
- [ ] 猎人枪时点（天亮宣布死讯后开枪）
      （config.GUN_OK_CAUSES 死因白名单已具备；时点规则待核）
- [ ] 女巫全程不可自救（封板判定依据1，见 P1-8）
      （救/毒落地分支仍零覆盖——开放项 6）
- [ ] 夜间顺序按板子配置 night_order
      （封板：梦魇→守卫→石像鬼→摄梦人→狼刀→女巫→预言家；见 P2-NEW）

## 角色与板子

- [ ] 机械狼学习技能（守护/毒药/机械狼枪/学习位次；时序：枪当夜、其余次夜）
- [ ] 特殊角色：白痴 / 骑士 / 守墓人 / 摄梦人 / 通灵师 / 白狼王 / 狼王 /
      梦魇 / 石像鬼（机械狼另列）
- [ ] 8 板配置（现 2 板；⚠️ A-2：mech 板需对齐封板板7=通灵师机械狼）
- [ ] 自爆系统（白狼王）

## 工程资产

- [x] agents/llm.py（多 provider/重试/退避/health_check）
      （v18.1 批次 D 交付；原 P0-9 半闭）
- [x] engine/ports.py（依赖倒置，可注入假决策器）
      （v18.1 批次 D：ask_*/tag_*/store_* ＋ install_fake）
- [x] per-seat 模型路由（"11 个不同 AI"硬需求）
      （v18.1 批次 D：AI_WW_MODEL_{seat} 逐席覆盖，A-1 已消）
- [ ] 人设卡完整字段（catchphrase/bio/aggression/wolf_style）
- [x] decision_log（三问复盘原料）
      （v18.1 批次 D：decision_log 进 eval_meta）
- [ ] 九维硬指标补全（现 5/9）
- [ ] linter 进三关（test_test_quality.py）
- [ ] 批次 6 遗产：tests 全套 / prompts/core.md / README（从未交付）
      （tests/ 已随 v18.0 装配与 v18.5 部分具备；prompts/core.md 仍未交付）
- [x] tests/test_structure.py（AST 结构断言＋README 一致性＋None 契约）
      （v18.5 新增，白名单唯一新测试文件）
- [x] scripts/smoke_nokey.py（第四关冒烟脚本）
      （v18.5 R4 恢复至批次 D 原档＋witch 键；观察项 1 闭合）

## 体验层

- [ ] 人类私密信息面板（EXP-3）
- [ ] 发言完整显示（去掉 60 字截断）（EXP-3）

## 已回填（v17.1–v17.2）

- [x] fact_check/claims（正则版；结构化版列 B2.5）
- [x] belief_deltas 消费（recall.py）
- [x] 记忆闭环渲染（render_beliefs，宪法口吻，金丝雀锁口吻）
- [x] 接口契约文档（ARCHITECTURE.md：STATE_KEYS 全集 23 键 + 角色集合 +
      A 系列问题）
