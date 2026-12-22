基于 snap-004 终极纯代码全量包1/2/3（v21.0）层头注释 v21.0-snap-004
# 架构精简版（消费关系表；信息量＝原层头）
| 层 | 文件 | 消费 | 被消费 | 原层头须知（保留） |
|---|---|---|---|---|
| 00 | config/comm/conftest/requirements/pyproject/.gitignore/core.md/ci.yml | 02 层 seating | 全员 | config 遮蔽问题→v22 Z-60 已修（config.py 并入 config/__init__.py） |
| 01 | types/parse/schema/glog/private | 02 层 emotion（glog）、09 层 speech_rules（comm） | 全部 | records 无源→M-01 已补 |
| 02 | state | 00/01 层 | 05/06 层 | 人设经 seating＋persona 装卡；死配置 seat_plan 已删 |
| 03 | emotion | 全部 | 01/04/06/08 层 | 三包未到→M-04 已补 |
| 04 | scoring/review | 01/03 层 | 05 层 meta、07 层 ports | aggregate 无源→M-08 已补；lead 加成行按条件表达式还原 |
| 05 | meta/database/learning | 02 层 | 02/04/06/08 层＋入口 | data/*.json 运行态不入库 |
| 06 | night/day/badgeflow | 02/03/05/07/01 层 | 入口 | settle/badge 无源→M-02/M-03 已补；源文两缺陷（viol 缩进、决斗不可达段）v22 已修（Z-61 等） |
| 07 | ports/comm/llm/config/seating | 全部 | 全部＋入口 | X-09 decider 注入已补；timeout 60 已统一 |
| 08 | agents/prompts/decisions/persona | 01/03/05/09/07 层 | 06 层经 ports、入口注入 | 包 10/14 覆盖批为准；memory/recall/focus 无源→M-05/06/07 已补 |
| 09 | engine/persona/speech_rules＋data 三 yaml＋requirements | pyyaml | 02/06/08 层 | 死变量 tail 原样；validate_all 15 卡 v22 转绿 |
| 10–11 | personas 卡 1–12 | 09 层 | 02/08 层 | 括注源文原样保留 |
| 12 | scripts 五件＋import_personas＋web/app | 全部 | CI/入口 | audit_keys 无源→M-10 已补；金丝雀 44→v22 45 |
| 13–17 | tests 35 | 全部代码 | CI | 缺件致红的测试 v22 全部可收集；新功能测试 8 到场 |
| 18 | personas 卡 13–15 | 09 层 | 02/08 层 | 15/15 齐 |
