# 复杂度超限清单（Q-33；radon cc -n B 首跑核定）
预登记候选（未实跑，等级待核定；超 B 级者入债并排 v23 拆分）：
| 函数 | 理由 | 拟拆分 |
|---|---|---|
| engine/night.py::_resolve | 死因分支（梦游/双刀/守救/毒/反伤/连坐） | 结算表驱动 |
| engine/night.py::_wolf_round | 夜聊→聚合→反驳→落地→快照→黑板 | 编排保留，各段已拆函数 |
| engine/day.py::_collect_ballots | 人类/AI/白痴/PK/归票锚定/护栏 | 投票者策略对象 |
| engine/day.py::_try_duel/_detonate | 状态机穿插 | 状态迁移表 |
| agents/prompts.py::private_info | 条目拼接长 | 已由 private 注册表分担 |
| engine/settle.py::settle_chain | 四步链＋白名单＋免疫 | 保持（金丝雀 AST 结构核依赖宿主 while） |
| engine/scoring.py::hard_scores | 九维分派 | 维度注册表 |
