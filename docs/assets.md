# 资产清单（v22.0-snap-007）
| 资产 | 路径 | 消费方 | 说明 |
|---|---|---|---|
| 板子 8 板 | data/boards/*.yaml（含 spec/interact/gun_ok/causes，R22-01） | config.BOARDS／night.NIGHT_HANDLERS | 加载期校验：每板 ≥1 神职（Z-15）；夜序处理器齐全 |
| 规则卡 | data/rules_cards.yaml | workshop.rules_cards／web /api/rules | ≥5 卡，id/title/text |
| 场景模板 | data/scenarios/*.yaml（≥20） | scenarios.names/build；selfplay --scenario | 首跑核目录实数 |
| 黑话词典 | data/slang.yaml | speech_rules.load_slang/slang_cap/check_slang | 术语＋熟练度→频率 |
| 法官台词 | data/judge_lines.yaml | speech_rules.judge_line | 全脚本化（X22-02） |
| 发言规则 | data/speech_rules.yaml | speech_rules.check_speech/rewrite_hint | 三段式＋禁忌＋节奏参考 |
| 开场白样例 | data/speech_examples.yaml | agents/persona.few_shot | 15 条风格参考 |
| 人设卡 15＋schema＋关系网 | personas/ | engine/persona；agents/persona | validate_all 空错 |
| 宪法 | prompts/core.md | agents/prompts._core_text | 竞技纪律 8 条 |
| 运行态（不入库） | data/meta.json、data/database.json、lessons.json、evolution.json、tests/cassettes | meta/database/lessons/persona/cassette | .gitignore 排除 data/*.json |
| 首跑录制件（不入库） | tests/golden、tests/cassettes | Q-31／R22-06 | 首跑后录制；b73 不计 |
