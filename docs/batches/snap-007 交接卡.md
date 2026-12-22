# snap-007 交接卡 v3（AI 狼人杀 · 2026-12-22 收工）
## 0. 一句话
74 红 → 18 红（469 绿，6 跳过，52 秒）；最新 commit 7db089e（大改批3）；剩 18 条病根已全部读出，13 条修法已定（见 §5）。
## 1. 环境
- PowerShell；.\.venv\Scripts\Activate.ps1；cwd D:\AI狼人杀；全树 LF（.gitattributes，autocrlf=false）
- 测试：python -m pytest -q --tb=line --continue-on-collection-errors（约 52 秒）；全文写 docs/packages/pytest_last.txt
- 每轮转录 docs/packages/last_run.txt；收工快照 docs/batches/last_run_snapshot.txt；全量包 docs/packages/snap-007（gitignore）
## 2. 工作方式
- 每轮一个整块复制回车 → 只贴本块输出；块首定义 fix；不要 Clear-Host；Start-Transcript/Stop-Transcript 包住整块
- 测试即规格：先用报错定位病根，能盲修直接修，修不了才打印；测试自身矛盾/硬编码座位错 → 修订测试并在 docstring 与提交说明注明
- fix 是逐字匹配（含缩进）——不确定缩进就用不含缩进的正则替换（cassette 那行是 4 空格缩进才没匹配上）
- 加了新文件后跑 tests/test_structure.py::test_b73 看实数，按实数改 README 的"N 文件（b73"
- 教学一步一步简化；技术上激进（一轮 10 处左右）；每批 git commit -m "... [skip ci]"
## 3. fix 函数（新窗口必贴）
function fix($p,$a,$b){ $c=[IO.File]::ReadAllText("$PWD\$p",[Text.Encoding]::UTF8); $n=([regex]::Matches($c,[regex]::Escape($a))).Count; if($n -eq 1){[IO.File]::WriteAllText("$PWD\$p",$c.Replace($a,$b),(New-Object Text.UTF8Encoding $false)); "已修复 $p"}else{"匹配 $n 次，停：$p"} }
## 4. 已修大类（勿重复）
Player 当字典／循环变量残留／emit kind 撞形参／Event.seq+EVENT_FIELDS.seq／GameArchive 测试辅助／reviewer format+dims 键／ports 禁边／R1 只判禁忌／泄密修复键／best_of default／lessons 导入清理／contracts ROOT parents[2]／导入图路径键／g["votes"]→g.votes（engine+tests）／coach 默认 []／板 spec+config.RULES_SPEC／警徽流依据／smoke 注释／cassette store 默认名复用当前仓／导出剔 wolf_channel+wolf_plan／cost.summary 以账本为准／scenarios 扩展名+BOARDS 校验／c2208 测试取 [0]／override 按 0..10 量表（c=credence/10，写入 int(round(c*10))）／private_info 二阶口径块／slang.yaml proficiency／data/speech_rules.yaml 补建／a2203 断言修订／dafeiyu 小鲸鱼→小鲸／LF 统一+.gitattributes
## 5. 剩余 18 红与既定修法
【可直接改——替换文本已定】
- n2202 family_of：engine/judge.py 第 45 行 `return str(FAMILY_OF.get(slug, slug))` → `return str(FAMILY_OF.get(slug) or (str(slug).split("-", 1)[-1] if "-" in str(slug) else slug))  # N22-02：未登记 slug 按 '-' 后缀归族`
- n2212×2 场景库：场景文件键是 id/title 不是 name。engine/scenarios.py 第 24 行改 `if isinstance(d, dict) and (d.get("name") or d.get("id")):`，第 25 行改 `out[str(d.get("name") or d["id"])] = d  # N22-12：第 6 包场景以 id 命名`。然后看 validate(ns[0]) 是否 []，不空再打印 workshop.validate_scenario
- r2201_gun_ok：config.RULES_SPEC 现为 {板名: spec}，测试要顶层有 "gun_ok" 或 "causes"。把 config/__init__.py 从 `# ── R22-01 规则即数据` 那行起到文件尾整段替换：try 块读 data/boards/*.yaml 的 spec 进 _boards（stem 与 name 都做键），RULES_SPEC = {"gun_ok": sorted(GUN_OK_CAUSES), "causes": sorted(set(GUN_OK_CAUSES) | {"毒杀", "反伤", "自爆", "决斗"}), "boards": _boards}；except 里 RULES_SPEC = {"gun_ok": sorted(GUN_OK_CAUSES), "causes": sorted(GUN_OK_CAUSES), "boards": {}}
- s2203×2 fold：fold 的派生键没人消费（grep 只有 test_glog 比相等）。整函数（events.py 37-61）改为：uniq 按 e.id 去重后，`out = {}` 逐事件 `out[e.kind] = out.get(e.kind, 0) + 1`（全 int、幂等）；settle.py 第 92 行 death 发射后加 `events.emit(g, "settle", p.id, cause=cause)  # S22-03：settle 类计数与结算链一致`
- c01 夜聊否定：night.py 第 363 行 objections 推导改为 `if proposal and t is not None and t != proposal and not _agrees(txt)`——否定句站位为 None，不算反对（现在被当成"反对刀"写进频道）
- Z-61 锚点：day.py 第 310 行 `"lw": False, "actor": t}], scene="exile") # Z-61：骑士以死谢罪` 中 `"lw":` 改为 `"lw" :`（锚点逐字含冒号前空格）；顺手删第 276-277 行我加的注释
- e01 team_dim：测试第 33 行第二天票 `{4: 5, 5: 3}` 自相矛盾（4 号没跟归票却要 100）→ 改 `{4: 7, 5: 3}`，docstring 注明
- f01×2：测试硬编码座位 3，但 seed=1 时 3 号是预言家（诊断已证：wolf=2）。两条测试各加 `other = next(q.id for q in g.players if q.id not in (seer.id, wolf.id))`，把 ever_ran/pk/退水断言里的 3 改为 other；代码 _can_vote_sheriff 已符合读法 B
【先打印十来行再改】
- c2202：rewrite_needed 逻辑对，疑 board._SELF_CLAIM 不含"村民"→ old_roles 空。打印 `Select-String engine\board.py '_SELF_CLAIM' -Context 0,2` 与 test_c_contracts 的 _claim_speech 助手；修法：正则加村民（或 ledger.build 另记"我是村民"）
- b02：503 字经 _speech_round 后 comm.log 没"结尾。"——四闸与 soft_truncate(600) 都不截，疑在 ports.ask_speech/schema 长度校验或 RecComm.ui_log。打印 day.py 125-150、ports.ask_speech，及 `Select-String engine\ports.py,engine\schema.py,comm.py,tests\util.py -Pattern '\[:\d+\]|max_len'`，找到 <503 的上限改掉
- 毒反：mech_guard_target==pt 分支正确，但被毒者仍死——刀口/其他死因落在 v 上。打印 test_night.py 80-92 与 night.py 540-600，确认死因后修
- z13：渲染超 1 字符（1201）——body 预算没扣 guard 前的换行。打印 engine/persona.py 193-235，预算减 1
- persona×3：渲染头"你是{name}…别人叫你：{called_by_others}"带社区名（61 条）；scan_tech 扫到铁律句里的"AI"；state.new_game 给人类 11 号也装了人设。打印 engine/persona.py 170-260 与 engine/state.py 的 persona 接线。修法：render_block 不渲染 name/called_by_others（留 self_address）；scan_tech 开头 `text = text.replace(GUARD, "")`；new_game 人类座位 personas[seat]=None
## 6. 新窗口开场三步
1. 激活 venv、cd 到项目；2. 贴本卡 + `Get-Content docs\packages\pytest_last.txt -Tail 30`；3. 说："继续修复，按卡上既定修法一次给一块"