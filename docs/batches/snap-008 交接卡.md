# ===== 交接卡 v4（snap-008）=====
## 0. 现状
- 结构分层已提交（d2bbd20）：day.py/night.py 门面＋6 子模块；README 文件数 153；全量 487 绿。
- 大改批5：金丝雀存活 9 条 → 8 个必杀测试＋4 条测试清单补 test_night；金丝雀 45/45 已达成（B16c；双胞胎锚点加前文唯一定位，test_structure 加锚点唯一性护栏）。
## 1. 下一块（既定）——✅ web 蓝图拆分已完成（B17）；✅ 账房拆分 meta_store+meta_hints / scoring_dims 已完成（B20-B22，门面转出；DATA 留门面、meta_store 经 _data() 调用时读）；✅ decisions 拆 speech_gen 已完成（B24，TWO_STAGE 留门面经 _two_stage() 调用时读）；✅ exile 拆 exile_duel／night_actions 拆 night_witch 已完成（B25，护栏测试与变异锚点改指新模块）；✅ prompts 拆 private_sheet／persona 拆 persona_validate 已完成（B27，SLIM/_CORE/_variant 留门面经 *_fac() 调用时读）
- web/app.py（443 行）拆蓝图：对局路由 / 评测档案 / 工坊；app.py 留工厂＋GAME 共享状态＋DEBUG 路由。契约测试只打 URL（test_client）＋app.url_map。
- GAME 在 _install_all 里重绑（global）：蓝图里的路由必须在调用时读 web.app.GAME（不能 import 时绑定）；先看 test_w_contracts._ready 怎么塞 GAME。
## 2. 惯例
- 每块 PowerShell；管道 python 前设 $OutputEncoding=UTF8；fix 逐字匹配（含缩进）；加了新文件跑 test_b73 按实数改 README；每批 git commit。
## 3. fix 函数（新窗口必贴）
function fix($p,$a,$b){ $c=[IO.File]::ReadAllText("$PWD\$p",[Text.Encoding]::UTF8); $n=([regex]::Matches($c,[regex]::Escape($a))).Count; if($n -eq 1){[IO.File]::WriteAllText("$PWD\$p",$c.Replace($a,$b),(New-Object Text.UTF8Encoding $false)); "已修复 $p"}else{"匹配 $n 次，停：$p"} }
## 4. 新窗口开场三步
1. 激活 venv、cd 到项目；2. 贴本卡 + Get-Content docs\packages\pytest_last.txt -Tail 30；3. 说："继续修复，按卡上既定修法一次给一块"