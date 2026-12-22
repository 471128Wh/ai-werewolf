# -*- coding: utf-8 -*-
"""跨局记忆：恩怨/画像/打法/衰减/终局印象/复盘沉淀。
恩怨语义（唯一标准）：被放逐者记恨投票者；偏置出现在被放逐者的 beliefs 里。
v1.2：B-02 record_game 幂等恢复（v18 的 meta_recorded 防重入在 v19 重写中丢失）——
同局指纹已入账则跳过；指纹存最近 20 个，防存档重放重复入账；
C-05 人类投票者不入恩怨（人类无档案，pkey=None 曾产生 target=None 的错配偏置）。
v21.0 snap-004：顺手修 10——record_game 写 appearances（轮换已改 seating 相位，不再消费；保留为观察数据）；
E-03 接线——familiar_block 尾部追加复盘反馈／对手建模／本局提醒（学习闭环进 private_info）。
v22.0-snap-007（R22-02／Z-12）：
- familiar_block_db(g, me, db=None)／tactic_line_db(g, w, data=None)：显式传库——热路径调用方可传入已加载的库，避免盘 I/O；
  familiar_block／tactic_line 既有签名不变，为其默认入口（交叠清单：prompts/night 调用点不变，第16包可切）。
- HOT_CACHE 开关默认 False（旧路径每次读盘）；True 时 _load/save 走 mtime 缓存（缓存返回深拷贝，防未 save 的修改污染）。
- Result／UnitOfWork：最小可逆的 Result 类型＋写盘一次的工作单元（database 第19包消费）。
Z-45（C-08 单次 record_game）重验通过：B-02 幂等（指纹＋meta_recorded）在位；≥3 用例在第24包。"""
from __future__ import annotations
import copy
import json
import pathlib
from dataclasses import dataclass
import config
from engine.types import by_id
from engine import database, learning

DATA = pathlib.Path(__file__).resolve().parents[1] / "data" / "meta.json"
TACTICS = ("悍跳", "深水", "冲锋", "倒钩", "煽动", "巡场")
HOT_CACHE = False  # R22-02 开关：默认 False＝旧路径（每次读盘）；零行为变化
_CACHE: dict = {}  # {str(DATA): (mtime_ns, data)}——仅 HOT_CACHE=True 时使用


@dataclass(frozen=True)
class Result:
    """R22-02 Result 类型：ok／value／error（替代静默异常；不抛）。"""
    ok: bool
    value: object = None
    error: str = ""


class UnitOfWork:
    """R22-02 最小可逆：收集对跨局档案的修改，commit 时统一 save（写盘一次）。
    契约：get/set 只改内存；commit() -> Result（无修改→value 0；写盘失败→ok False 带错误摘要）；不抛。"""
    def __init__(self, data: dict | None = None) -> None:
        self.data = data if data is not None else _load()
        self.dirty = False

    def get(self, key, default=None):
        return self.data.get(key, default)

    def set(self, key, value) -> None:
        self.data[key] = value
        self.dirty = True

    def commit(self) -> Result:
        if not self.dirty:
            return Result(True, 0)
        try:
            save(self.data)
        except Exception as e:  # noqa: BLE001 —— 写盘失败回 Result，不静默
            return Result(False, None, str(e)[:80])
        return Result(True, 1)


def _mtime() -> int:
    return DATA.stat().st_mtime_ns if DATA.exists() else -1


def _load() -> dict:
    if DATA.exists():
        if HOT_CACHE:
            c = _CACHE.get(str(DATA))
            if c and c[0] == _mtime():
                return copy.deepcopy(c[1])
        try:
            d = json.loads(DATA.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001 —— 坏档案不致命：回空档案
            return {}
        if HOT_CACHE:
            _CACHE[str(DATA)] = (_mtime(), copy.deepcopy(d))
        return d
    return {}


def save(data: dict) -> None:
    DATA.parent.mkdir(parents=True, exist_ok=True)
    DATA.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    if HOT_CACHE:
        _CACHE[str(DATA)] = (_mtime(), copy.deepcopy(data))


def pkey(g, p):
    """档案键 = 人设名；人类/无人设 → None（不进档案）。"""
    per = g.personas.get(p.id) or {}
    return per.get("name")


def _mw():
    return config.PERSONAS.get("meta_weight", {})


def _game_fp(g) -> str:
    """局指纹（B-02）：同板同天同死亡序列视为同一局——防重复入账与存档重放。"""
    deaths = ",".join(f"{d['pid']}:{d['cause']}" for d in g.deaths)
    return f"{g.board_id}|{g.winner}|{g['day']}|{deaths}"


def _add_grudge(prof, key, reason, gn):
    prof.setdefault("grudges", []).append({"target": key, "game": gn, "reason": reason})


def _record_grudges(prof, g, gn, holder_pid):
    """只统计放逐票：把我投出局的人，我才记仇。竞选项/警长票不进恩怨（防污染）。
    P0-3：只处理 holder_pid 自己的放逐（多放逐局不串档）。
    C-05：人类投票者 pkey=None → 不记（无档案，防 target=None 错配）。"""
    for d in g.deaths:
        if d.get("cause") != "放逐" or d["pid"] != holder_pid:
            continue
        for v in g.votes:
            if v.get("kind") == "放逐" and v.get("day") == d.get("day"):
                for vid, tgt in (v.get("ballots") or {}).items():
                    if tgt == d["pid"] and vid != d["pid"]:
                        vk = pkey(g, by_id(g, vid))
                        if vk:
                            _add_grudge(prof, vk, f"第{gn}局投票放逐我", gn)


def _tactic_of(g, pid):
    log = [e for e in g.get("wolf_tactic_log", []) if e.get("pid") == pid]
    return log[-1].get("tactic") if log else None


def _dominant_tactic(g, pid):
    cnt = {}
    for e in g.get("wolf_tactic_log", []):
        if e.get("pid") == pid and e.get("tactic") in TACTICS:
            cnt[e["tactic"]] = cnt.get(e["tactic"], 0) + 1
    return max(cnt, key=cnt.get) if cnt else _tactic_of(g, pid)


def record_game(g) -> None:
    """局终沉淀：没打完的局不进档。战绩/胜率/角色史/投票命中/打法画像/归票号召力。
    B-02 幂等：同局指纹已入账则跳过（eval/postgame/web 多路径调用安全）。
    顺手修 10：appearances 按人设名记最近上场局号（观察数据；轮换由 config.seating 相位决定）。"""
    if g.winner is None:
        return
    fp = _game_fp(g)
    if g.get("meta_recorded") == fp:
        return
    data = _load()
    recent = data.get("recent_fps", [])
    if fp in recent:
        g["meta_recorded"] = fp
        return
    data["games_total"] = data.get("games_total", 0) + 1
    gn = data["games_total"]
    for d in g.deaths:
        if d.get("cause") == "放逐":
            dead = by_id(g, d["pid"])
            k = pkey(g, dead)
            if k:
                _record_grudges(data.setdefault(k, {}), g, gn, d["pid"])
    for p in g.players:
        k = pkey(g, p)
        if not k:
            continue
        prof = data.setdefault(k, {})
        data.setdefault("appearances", {})[k] = gn  # 顺手修 10
        prof["games"] = prof.get("games", 0) + 1
        won = (g.winner == "狼人") == (p.role in config.WOLF_ROLE_NAMES)
        prof["wins"] = prof.get("wins", 0) + (1 if won else 0)
        prof["roles"] = (prof.get("roles", []) + [p.role])[-10:]
        for v in g.votes:
            if v.get("kind") != "放逐":
                continue
            t = v["ballots"].get(p.id)
            if t:
                prof["vote_total"] = prof.get("vote_total", 0) + 1
                prof["vote_hits"] = prof.get("vote_hits", 0) + (
                    1 if by_id(g, t).role in config.WOLF_ROLE_NAMES else 0)
        # 打法画像（按夜累积取主导）
        tac = _dominant_tactic(g, p.id)
        if tac:
            slot = prof.setdefault("tactics", {}).setdefault(tac, {"n": 0, "ok": 0})
            slot["n"] += 1
            death_day = next((d["day"] for d in g.deaths if d["pid"] == p.id), 99)
            slot["ok"] += (death_day >= 3)  # 成功=用该打法撑过前 3 天
        # 归票号召力（警长归票跟票率）
        cp = prof.setdefault("call_power", {"calls": 0, "voters": 0, "followed": 0})
        for v in g.votes:
            if v.get("kind") != "放逐" or not v.get("call") or v.get("caller") is None:
                continue
            if v["caller"] == p.id:
                cp["calls"] += 1
                for vid, t in v["ballots"].items():
                    if vid != p.id:
                        cp["voters"] += 1
                        cp["followed"] += (t == v["call"])
    recent.append(fp)
    data["recent_fps"] = recent[-20:]
    save(data)
    g["meta_recorded"] = fp


def apply_meta_to_beliefs(g) -> None:
    """开局把旧怨注入信念：只加关注先验（+bias 封顶 cap），方向 = 持有者 → 仇人。
    竞技护栏（v16.1）：封顶 6——单凭旧怨永远到不了重点怀疑，真怀疑靠本局证据。"""
    data = _load()
    gn = data.get("games_total", 0)
    mw = _mw()
    bias = mw.get("grudge_bias", 0)
    cap = mw.get("cap", 6)
    decay = mw.get("decay_games", 5)
    for p in g.players:
        me = pkey(g, p)
        if not me:
            continue
        prof = data.get(me, {})
        cur = g.beliefs.setdefault(p.id, {})
        reasons = g.belief_reasons.setdefault(p.id, {})
        for gr in prof.get("grudges", []):
            if gn - gr.get("game", 0) > decay:
                continue  # 旧怨衰减失效
            tgt = next((q for q in g.players if pkey(g, q) == gr.get("target")), None)
            if tgt is None or tgt.id == p.id:
                continue
            if bias > 0:
                cur[tgt.id] = min(cur.get(tgt.id, 5) + bias, cap)
                reasons[tgt.id] = f"旧怨（仅作关注先验）：{gr.get('reason', '')}"


def familiar_block(g, me) -> str:
    """老朋友档案（默认入口，签名不变）：委托 familiar_block_db（库按需加载）。"""
    return familiar_block_db(g, me)


def familiar_block_db(g, me, db: dict | None = None) -> str:
    """老朋友档案：谁记得我 / 我记得谁 / 战绩 / 打法数据——只作关注先验，不构成怀疑依据。
    v21.0 snap-004（E-03 接线）：尾部追加【复盘反馈】（跨局学习）＋【对手建模】（本局判读聚合）＋【本局复盘提醒】——
    复盘结果经此处进 private_info，改变下一局发言/投票/刀口决策（只读，不写盘）。
    v22.0-snap-007（R22-02／Z-12）：db 显式传参（database 库；None＝按需加载）——热路径调用方可复用已加载的库。"""
    data = _load()
    db = db if db is not None else database.load()
    inner = learning.in_game_note(g, me)
    if data.get("games_total", 0) == 0:
        return "（首局，暂无历史）" + (f"\n【本局复盘提醒】{inner}" if inner else "")
    me_key = pkey(g, me)
    if not me_key:
        return ""
    my = data.get(me_key, {}).get("grudges", [])
    lines = []
    for q in g.players:
        if q.id == me.id:
            continue
        q_key = pkey(g, q)
        if not q_key:
            continue
        prof = data.get(q_key, {})
        if not prof.get("games"):
            continue
        wr = round(100 * prof.get("wins", 0) / prof["games"])
        va = (f"，投狼准确率{round(100 * prof.get('vote_hits', 0) / prof['vote_total'])}%" if prof.get("vote_total") else "")
        roles = "、".join(prof.get("roles", [])[-3:])
        line = f"{q.id}号·{q_key}：同局{prof['games']}次，胜率{wr}%{va}，近三局[{roles or '无'}]"
        his = [x for x in prof.get("grudges", []) if x.get("target") == me_key]
        mine = [x for x in my if x.get("target") == q_key]
        if his:
            line += f"；他记得你（{his[-1]['reason']}）"
        if mine:
            line += f"；你记得他（{mine[-1]['reason']}）"
        tells = prof.get("tells", [])[-2:]
        if tells:
            line += f"；印象：{'；'.join(tells)}"
        tacs = prof.get("tactics", {})
        if tacs:
            tp = "、".join(f"{k}{v['ok']}/{v['n']}" for k, v in list(tacs.items())[:2] if v.get("n"))
            if tp:
                line += f"；打法[{tp}]"
        cp = prof.get("call_power", {})
        if cp.get("calls") and cp.get("voters"):
            line += f"，归票号召力{round(100 * cp['followed'] / cp['voters'])}%"
        lines.append(line)
    tails = []
    note = learning.cross_game_note(db, me_key)
    if note:
        tails.append("【复盘反馈（跨局学习，只作改进提醒）】" + note)
    om = learning.opponent_model(g, me)
    if om:
        tails.append("【对手建模（本局判读聚合，只是先验）】" + om)
    if inner:
        tails.append("【本局复盘提醒】" + inner)
    body = "\n".join(lines) if lines else "（老朋友暂无对局档案）"
    return "\n".join([body] + tails)


def tactic_line(g, w) -> str:
    """过往战术统计（默认入口，签名不变）：委托 tactic_line_db。"""
    return tactic_line_db(g, w)


def tactic_line_db(g, w, data: dict | None = None) -> str:
    """过往战术统计（供夜间分工讨论注入——跨局策略进化）。
    v22.0-snap-007（R22-02／Z-12）：data 显式传参（跨局档案；None＝按需加载）。"""
    data = data if data is not None else _load()
    prof = data.get(pkey(g, w), {}) or {}
    t = prof.get("tactics", {})
    parts = [f"{k}{v['ok']}/{v['n']}" for k, v in t.items() if v.get("n")]
    return ("你的跨局打法数据（成功=用该打法撑过前3天）：" + "、".join(parts[:3])) if parts else ""


def append_tells(name_notes: dict) -> None:
    """终局印象入档（白名单：只接受本库人设名——防幻觉名字孤儿档案）。"""
    valid = {per["name"] for per in config.PERSONAS["personas"]}
    data = _load()
    for name, note in name_notes.items():
        if name not in valid or not note:
            continue
        prof = data.setdefault(name, {})
        prof["tells"] = (prof.get("tells", []) + [str(note)[:30]])[-6:]
    save(data)


def write_review_to_meta(a, result) -> None:
    """九维滚动均值 + MVP/SVP/LVP 次数 + 评审准确率，写入跨局档案（A-06：作为 ports.review_sink 注入）。"""
    if not result.get("ok"):
        return
    data = _load()
    pid2key = {p["pid"]: p.get("persona") for p in a.players}
    for pid, key in pid2key.items():
        if not key:
            continue
        prof = data.setdefault(key, {})
        dims = result.get("peer_dims", {}).get(pid)
        if dims:
            n = prof.get("review_n", 0)
            old = prof.get("dims", {})
            prof["dims"] = {d: round((old.get(d, 0) * n + float(v)) / (n + 1), 1) for d, v in dims.items()}
            prof["review_n"] = n + 1
        for k in ("mvp", "svp", "lvp"):
            if result.get(k) == pid:
                prof[k] = prof.get(k, 0) + 1
        acc = result.get("voter_accuracy", {}).get(pid)
        if acc is not None:
            n = prof.get("review_vote_n", 0)
            prof["review_acc"] = round((prof.get("review_acc", 0.0) * n + acc) / (n + 1), 2)
            prof["review_vote_n"] = n + 1
    save(data)
