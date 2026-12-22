# ARCHITECTURE · 接口契约速查（v21.0，55 键·快照 v21.0-snap-004）

## 1. 状态访问双轨制（P0 事故最高发区）
- dataclass 字段（禁止 g["x"]）：players/board_id/winner/votes/deaths/beliefs/belief_reasons/personas
- 状态键（禁止 g.x）：g["x"]，x ∈ STATE_KEYS（恰 55 键，engine/types.py 单一真源）
- 易混三对：votes(字段) vs pending_deaths(状态键)；deaths(字段) vs day_ended(状态键)；board(状态键) vs board_id(字段)
- g.get/setdefault/pop/del 与 g[...] 同受 STATE_KEYS 审计（scripts/audit_keys.py 四查）
- Player.get 白名单：拼错键 KeyError，绝不静默返回 None
- ⚠ V-01 教训：beliefs/belief_reasons 是 Game 字段——g["beliefs"] 必 KeyError（memory 已修）
- eval_meta 子键（eval_meta 为状态键，子键不受白名单审计）：snapshots/events（G-03）、invalid_targets（E-01#3）、vote_layers（D-04）、vote_violations、decision_log、seat_providers（G-01）、fallback_seats、token_usage

## 2. STATE_KEYS（55；七域并集）
core(7)：day, phase, board, first_night_done, pending_deaths, day_ended, detonations_total
sheriff(8)：sheriff, sheriff_flow, sheriff_election_done, sheriff_call, election_state, election_runners, ever_ran_for_sheriff, pk_candidates
day(5)：speeches, speech_dir, vote_intent, duel_used, phrase_counts
mind(4)：emotions, opponent_reads, memory_notes, recent_attacks
night(20)：night_log, guard_target, guard_last, guard_blocked, mech_guard_target, mech_guard_used, knife_second, witch_save_target, witch_poison_target, mech_poison_target, mech_poison_used, poison_actor, witch_used, feared_tonight, fear_last, dreamer, dreamer_last, dream_twice, mech_learned, mech_learn_night, mech_double_used
wolf(8)：wolf_channel, wolf_tactic_log, _wolf_knife_prefs, knife_second, wolf_plan, knife_results, wolf_strategy, wolf_jumper
meta(3)：meta_recorded, review, eval_meta
（已删死键：votes_today/dead_today/hunter_gun；detonations_today→detonations_total 局级；v21.0 snap-004 新增 F-01 两键）

## 3. 角色集合
- WOLF_ROLE_NAMES = {狼人, 机械狼, 白狼王, 狼王, 梦魇, 石像鬼}
- SMALL_WOLF_ROLES = {机械狼, 石像鬼}（互不知晓者：频道/情绪/刀协商全走特殊分支）
- WOLF_TEAM_ROLES = tuple(前者 − 后者)（知情狼；state 内变量名 informed_wolves）
- DETONATE_ROLES = (狼人, 白狼王, 狼王, 梦魇)——机械狼/石像鬼不可自爆

## 4. 夜间顺序（封板 v2.4·G-2）
- 板 1–5/7/8：梦魇→守卫→石像鬼→狼刀→预言家→女巫（+板专属 learn/medium/gravekeeper）
- 板 6（摄梦人狼王）例外：摄梦人→狼刀→女巫→预言家
- 「死亡原因归档」（G-8）不是玩家行动：开枪资格由死因白名单在天亮结算时判定（settle._can_gun），不列入 night_order
- 梦魇阻断范围（G-10）：仅预言家/女巫/守卫/狼人可被恐惧——其余与梦魇永不同板，feared 死分支已删（A-02）

## 5. 死因字符串全集（写抑制白名单前必查）
夜刀/双刀/毒杀/反伤/梦游连坐/梦游二次/枪杀/放逐/自爆/白狼王带走/决斗
GUN_OK_CAUSES = (夜刀, 放逐, 枪杀)；双刀在 settle 显式视同狼刀

## 6. night_log 契约（meta/recall/prompts 依赖）
刀{night,kind:"刀",target,by}
验{…,result}
毒/守/救/学习/恐惧/摄梦/追刀/石像鬼查/通灵/学习验
守墓{…,result=好人/狼人/无信息}
刀口告知{…}（C-02）

## 7. 双爆两日流程状态机（A-01·G-7·裁决 8）
election_state：pending → interrupted（第一爆）→ cancelled（第二爆）→ done；两爆不同天；detonations_total 局级
B-91（snap-004 返工）：_sheriff_election 加 `if not resume and not _election_speeches(...)`——恢复日不重复警上发言
PK-1（snap-004 顺手修）：_election_vote 平票 → _election_pk_speeches → 重投；唯一当选者不再多发一次

## 8. 解析统一出口（C-01）
engine/parse.parse_seat(raw, cands=None, allow_zero=False)；is_negated(text, verb=None)／negates(text, verb) 唯一否定判定出口
B-3（snap-004）：_VERB_SEAT 在场优先取动词后目标（"我觉得3号可疑，归票5号"→5）
F-12：decisions._normalize_action 裸 target 输出"X号"；X-01：detonate 带 target → "自爆带X号"

## 9. 偏置三处同源（改一处必须同步另两处）
宪法边界表 [0,7] / recall.BIAS_CEIL=7 / 跨局恩怨封顶 6（meta_weight.cap）

## 10. LLM 契约（C-06/C-08/G-02/G-01）
- ports 五方法：ask_decide/ask_speech/tag_emotion/store_read/wolf_channel_round；**ports.install(decisions) 生产入口必装（X-09）**
- 评审通道：ports.install_review(ask, ballot, sink=None)——ask(kind, messages) 两参、messages 为 list；sink(archive, result) 回写跨局档案（meta.write_review_to_meta，A-06）；未注入 → ok:False"评审通道未注入"；复盘失败 render_report 先打 reason
- ask_messages(messages, temperature, max_tokens, retries, meta=None)：回退 meta["review_fallback"]；token meta["token_usage"]
- **G-01 per-seat provider**：config.resolve_provider(seat) -> (model, base_url, api_key, fell)——座位级 env ＞ 全局 env ＞ PROVIDER_SEATS 占位 ＞ FALLBACK；llm.call_llm/ask_messages(seat 0)/health_check 全经此出口；座位 provider 写 eval_meta.seat_providers
- **G-04**：MODEL_ROUTER 仅为导入快照；运行期真源＝resolve_provider/resolve_model；router_matches_runtime() 核一致
- 发言预算：SPEECH_DIGEST_KEEP=24 / SPEECH_CTX_CHARS=12000 / QUOTE_CHARS=600＝SPEECH_SOFT_CAP

## 11. 幂等与边界
- meta.record_game：同局指纹＋recent_fps 滚动 20 窗；database.record_game 同指纹不重入
- settle.settle_chain：同 (pid,cause) 重复投递只结算一次（C-07）
- 夜间强制行动解析失败重问一次（C-03）；E-01#3：解析失败计 eval_meta.invalid_targets[pid]；A-05：记 schema_reject 事件
- UI 私密门控（V-03）不变；B-01 观察面板只读、不进任何提示词

## 12. A 系列问题清账
A-1 per-seat 路由（G-01 落地）；A-2 mech 板对齐；A-3 meta_weight 混装过滤；A-4 SMALL_WOLF_ROLES 命名文档化；
A-5 STATE_KEYS 55 键（v20.1：−3 死键＋3 新键；v21.0：＋F-01 两键）

## 13. v21.0 增量①：七域（A-03）与记录数据类（A-02）
- 七域并集＝白名单（模块加载自检不重叠）；domain_of(key) 反查（B-87 参数注解）
- Death/Vote 数据类（keys() 使 dict(d) 成立）；涟漪 dict 化：types.to_dict／scoring.archive_view／postgame._archive_from_dict
- 金丝雀：条数单源＝len(MUTATIONS)（**44**）；锚点 day 6／night 9／settle 4／badge 1／scoring 2／其余 22

## 14. v21.0 增量②：否定统一（P-02/B-68，engine/parse.py）
_NEG_WORDS 唯一词表；is_negated 句首到动词整段；negates 小句起点到动词整段；parse_seat 数字之前含否定词即拒绝
声明口径：'不是，我自爆' 判否定（假阴性接受）

## 15. v21.0 增量③：对齐返工收口批契约（三-A）
女巫四函数（B-75）／_agrees 唯一同意出口（B-62）／竞选投票拆分（Q-02）／B-76 全员上警直接终结／B-65 AI 解析失败计违规／B-64 定序模数＝len(g.players)／B-58 落选不服／P-06 免疫日志门控／P-04 smoke 走到投票

## 16. v21.0 增量④：snap-004 地基与规则（A-04/05/06、F-01、G-03）
- **A-04 私密信息注册表（engine/private.py）**：所有"按角色/按人"私密条目经 register/render；teammates 键＋rest_keys；X-02 恐惧条目对被恐惧者（AI 与人类同口径）渲染；B-7 学习查验结果对机械狼本人可见
- **A-05 schema（engine/schema.py）**：validate_action(phase, text)／validate_snapshot(rec)／reject(g, phase, actor, raw, reason)→ eval_meta.events（kind=schema_reject）；写入点：day._election_ballots／night._pick_target／_seer_action／_night_talk（夜聊违规只记事件）
- **A-06**：review 不 import meta；ports.review_sink() 未注入则跳过回写
- **F-01（G-9 读法 B）**：day._can_vote_sheriff(g, pid, stage) 唯一判定出口；ever_ran_for_sheriff 在 _election_runup 写入、pk_candidates 在平票时写入；stage 非法抛 ValueError
- **G-03 结构化日志（engine/glog.py）**：SNAPSHOT_FIELDS＝t/day/phase/kind/actor/basis/raw/parsed/state；存储 eval_meta.snapshots／events；query(g, kind/actor/day)；attach(archive, g)；写入点：decide（ai_decide）／speech（ai_speech＋day._speech_round）／vote（_collect_ballots）／knife（night._wolf_round）

## 17. v21.0 增量⑤：人设与行为（D-06／D-05／D-01~04／D-07）
- **D-06**：personas/*.yaml ×15（schema.json；三处文本修正已写入）；config/seating.py（LOCKED 7／SWAPPABLE 4／_PHASE；seat_persona(seat, game_no, human_seat=HUMAN_SEAT)，human_seat=None＝评测模式 11 号走 EVAL_SEAT11）；state.new_game 按 seating 装卡，卡缺回退 seating.config_entry；engine/persona.py（load/validate/scan_tech/TEXT_FIXES/render_block≤1200/relation_lines）；agents/persona.py（system_persona_block／few_shot／filter_output）；relationships.yaml AI↔AI 双向声明校验
- **D-05**：engine/speech_rules.check_speech（三段式恰 3 段；禁数值/元描述/场外/科技词）；day._polish_speech ⓪ 骨架校验→ AI 重写一次；输出层科技词守卫（persona.scan_tech）；法官台词 data/judge_lines.yaml（speech_rules.judge_line；comm.judge）
- **D-01/03**：prompts._tactic_line（女巫药物引诱／预言家留验／狼侧诈药）；night._witch_potion d01 提示
- **D-02**：decisions.strategy_desc(g)——WOLF_STRATEGIES desc 进 wolf_channel_round 与 wolf_plan.strategy
- **D-04**：day._vote_layer(g, v, cands) -> ("归票"/"冲票"/"保票"/"自由", hint)；写 eval_meta.vote_layers
- **D-07**：engine/badgeflow.py targets(g, kind, db)——查杀→logic 画像降序／金水→lead／双预言家→座位号大者优先／女巫→被公开攻击数／猎人→声明身份者；_profile_rank 人类以"你"为档案键（11 号可接警徽）；badge_flow 生成学习样例式发言；无口信

## 18. v21.0 增量⑥：评分、数据与对话（E-01／E-02／C-01／E-03）
- **E-01**：scoring.GameArchive ＋eval_meta/wolf_tactic_log/knife_results/phrase_counts/wolf_plan/snapshots/events；speech_score（长度 40%＋三段 40%＋禁数值 20%）／team_score（知情狼参与集体刀比例；互不知晓者 50；好人跟归票率）／rules_score（100−15×拒绝−10×禁数值发言；无数据 50；金丝雀锚点行 `score = 100 - 15 * rejects`）／adapt_score（归票变更跟随率）／lead_score（follow_rate＋_attack_targets 指认加成）；clamp [0,100]；counters() 读 invalid_targets；review.hard_dims＋render 四维明细
- **E-02**：engine/database.py——record_game（指纹不重入；hard_dims→画像 dims 滚动均值）／profile／profile_line／similar（同板 3／同天 1／同策略 2／同警长 2）／add_error·errors_of／store_persona_samples·openers_of／basis_for（刀口依据：逐座画像行）
- **C-01**：night._night_talk（TALK_ROUNDS=3；提示含"数据库画像·刀口依据"＋前文引用；wolf_channel 记 round；P-02 否定不计提案）→ _aggregate_knife→反驳轮→刀口落地；_render_blackboard 全文（B-02）；G-03 knife 快照 basis＝"夜聊协商"＋画像
- **E-03**：engine/learning.py——cross_game_note（games<2 不学；每 3 局重算缓存）／tactic_hints／opponent_model／vote_weights（提示层，不进计票）／in_game_note／absorb_game_errors；接线点＝meta.familiar_block 尾部三段→private_info→全部决策相位

## 19. v21.0 增量⑦：观察、入口与工程（B-01／B-02／X-09／G-01/02/04）
- **B-01**：web/app.py `/api/observe`（glog.query 快照＋wolf_channel 全文＋speeches＋vote_layers＋invalid_targets；按座位筛选）、`/api/private`（仅人类自己的 private_info）、`/observe` `/private` 页；只读、不代打；静态守卫 test_observe（engine/agents 零引用路由）
- **B-02**：day/night/comm/web 去 60/50 字截断；`/api/log` 全量
- **X-09**：ports.install(decisions)＋三入口接线（web._install_all／eval.run／postgame.play_and_review·--save）
- **E-02/E-03 入口**：eval/postgame/web 局终 database.record_game＋learning.absorb_game_errors＋save
- **G-02**：pyproject.toml（ruff/mypy/coverage/radon/vulture 配置段）＋scripts/vulture_whitelist.py
- **计数（b73 口径）**：项目 99 文件（不含 docs/、data/、运行态）；tests/ 35 文件；STATE_KEYS 55；金丝雀 44
