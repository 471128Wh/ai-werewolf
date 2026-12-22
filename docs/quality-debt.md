# 质量债登记（v22.0-snap-007；R-27-4 只记不返工）
| # | 债 | 位置 | 处置 |
|---|---|---|---|
| 1 | 模块级单例（_decider/_review） | engine/ports.py | S22-01 要求去全局：保留（测试夹具与生产入口注入契约依赖 reset）；v23 改 ContextVar 或显式传递 |
| 2 | print 输出 | scripts/postgame/eval/smoke/mutation_check/selfplay | CLI 用途保留；engine/agents 已零 print；logging 替换仅对库代码 |
| 3 | 缺参数注解/隐式 Any | meta/database/learning/scoring/review/night/day/badgeflow/decisions 旧函数 | Q-24 未覆盖旧代码；新增/修改函数已带注解；v23 逐文件 |
| 4 | meta.DATA 路径常量 | engine/meta.py | R22-02 已给 UnitOfWork/Result＋familiar_block_db 传库；Repo 注入仅在 database |
| 5 | 源码断言保留清单 | tests/test_boundary/test_observe/test_badge/test_rules/test_structure | R22-03 清单（信息边界 grep／金丝雀锚点／结构核）；其余已改行为/AST（Z-24） |
| 6 | 门禁未实跑 | ruff/mypy/bandit/radon/coverage/vulture | 配置齐；首跑清单入 docs/changelog.md |
| 7 | 契约测试定位器 skip | tests/contracts | 候选名全缺即 skip＝"未验·待核"；首跑后逐项转断言或红 |
