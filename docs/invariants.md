# 不变量（v22.0-snap-007）
## 对局不变量（engine/invariants.py，N22-08；tests/contracts/test_n_contracts、tests/chaos/test_chaos_invariants）
I01 死亡记录座位在座且身份一致｜I02 票目标在座且不投自己｜I03 警徽持有者在座｜I04 相位合法且天数 ≥0｜I05 女巫药量 ∈{0,1} 且与 witch_used 一致｜I06 竞选状态四态｜I07 狼队计划角色均为知情狼｜I08 发言座位在座且标签在册｜I09 信念尺度 0..BIAS_CEIL｜I10 pending_deaths 不重复。
## 严格层（engine/types.py）
slots 禁动态属性；__setattr__ 字段白名单；STATE_KEYS 55 键白名单（七域并集、无重叠）；Player.get 白名单（拼错键报错）。
## 规则铁律
屠边判定、无屠城（D-19）｜女巫全程不可自救｜同守同救则死｜互不知晓者零队友信息（机械狼/石像鬼）｜机械狼永远验出狼人｜守墓仅阵营｜每板 ≥1 神职（Z-15）｜夜序处理器齐全｜发言三段式＋四禁忌｜投票理由须本局证据（护栏）｜归票锚定。
## 信息边界铁律
performed 永不进 prompt｜observe 路由不进 prompt（audit.machine_proof_not_in_prompt）｜engine 不 import agents｜狼可撒谎不可自相矛盾、不泄底｜学习只改 StyleVector 参数不改人格（身份锚）｜新路径默认关、旧路径默认走。
## 配置严格（Q-40）
缺模型 → FALLBACK_MODEL 且 fell=True 可观测；座位级 env 优先；BOARDS 加载期校验；env 快照过期可观测（router_matches_runtime）。
