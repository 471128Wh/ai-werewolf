# -*- coding: utf-8 -*-
"""E-02 数据库（v21.0 snap-004 层 3）：结构化存储＋相似局面检索＋玩家画像＋AI 失误库＋人设/开场白样例分库。
存储：data/database.json（运行态，.gitignore 已覆盖 data/*.json）
{"games": [局记录], "profiles": {人设名: 画像}, "errors": [失误], "personas": {slug: 卡}, "openers": {人设名: 开场白}}
契约（零 LLM；全部不抛；缺文件＝空库）：
- record_game(g, result=None) -> dict：局终入库。指纹＝g["meta_recorded"] 或 board|winner|day|死亡序列；重复不重入。
  画像按人设名聚合：games/wins/roles/dims 滚动均值/tactics/errors 计数（result 含 hard_dims 时写入）。
- profile(db, name) -> dict；profile_line(db, name) -> str：画像行（C-01 刀口依据与 E-03 输入——消费在包 10/11）。
- similar(db, board_id, day, wolf_strategy=None, sheriff_name=None, top_k=3) -> list：相似局面（同板 3 分／同天数 1 分／
  同策略 2 分／同警长人设 2 分；0 分不返回）。
- add_error(db, name, kind, detail) / errors_of(db, name)：AI 失误库。
- store_persona_samples(db, cards, openers) / openers_of(db, name)：人设与开场白样例分库存储。
- basis_for(db, g) -> dict[pid, str]：刀口决策依据——候选（全部非本座位 AI）的画像行（E-02 验收：
  刀口决策能检索到画像；"禁止随机刀/座位概率刀"由 C-01 消费本函数闭合）。
v22.0-snap-007（阶段 10，R22-02／D22-02／D22-05）：
- R22-02 Repository 注入：Repo(path)＋install_repo(repo)／repo()；HOT 开关默认 False（load/save 每次读盘＝旧路径）；
  True 时按 mtime 缓存（返回深拷贝）；UnitOfWork／Result：写盘一次（与 meta.UnitOfWork 同口径——本模块不 import meta，避免循环）。
- dims 合一：UNIFY_DIMS 开关默认 False（旧路径＝meta 写 peer_dims 滚动均值、database 写 hard_dims 均值）；unified_dims() 单源读取。
- D22-02：few_shot_from_db(db, board_id, day, …) -> Top-3 相似局面 few-shot 行（供 learning.prompts 消费）。
- D22-05：record_lessons_stats(db, store) -> 知识仓概览入库（观察数据）。"""
from __future__ import annotations
import copy
import json
import pathlib
from dataclasses import dataclass
import config
from engine.types import by_id
DB_PATH = pathlib.Path(__file__).resolve().parents[1] / "data" / "database.json"
DIM_KEYS = ("info", "logic", "speech", "mind", "tactic", "team", "rules", "lead", "adapt")
HOT = False  # R22-02 开关：默认 False＝旧路径（每次读盘）
UNIFY_DIMS = False  # R22-02 dims 合一开关：默认 False＝旧路径（meta peer_dims 优先）
_cache: dict = {}  # {str(path): (mtime_ns, data)}——仅 HOT=True 时使用
_repo = None  # 注入的 Repo（None＝模块函数直接走 DB_PATH——tests monkeypatch DB_PATH 仍生效）
@dataclass(frozen=True)
class Result:
    """R22-02 Result 类型：ok／value／error（不抛）。"""
    ok: bool
    value: object = None
    error: str = ""
def _mtime(path) -> int:
    return path.stat().st_mtime_ns if path.exists() else -1
def _read(path) -> dict:
    if HOT:
        c = _cache.get(str(path))
        if c and c[0] == _mtime(path):
            return copy.deepcopy(c[1])
    if not path.exists():
        return {"games": [], "profiles": {}, "errors": [], "personas": {}, "openers": {}}
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 —— 坏库不致命：回空库，不抛
        d = {}
    for k in ("games", "profiles", "errors", "personas", "openers"):
        d.setdefault(k, [] if k in ("games", "errors") else {})
    if HOT:
        _cache[str(path)] = (_mtime(path), copy.deepcopy(d))
    return d
def _write(path, db: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(db, ensure_ascii=False, indent=1), encoding="utf-8")
    if HOT:
        _cache[str(path)] = (_mtime(path), copy.deepcopy(db))
class Repo:
    """Repository：显式路径＋缓存；load/save 委托 _read/_write（HOT 开关决定是否走缓存）；uow() 取工作单元。"""
    def __init__(self, path=None) -> None:
        self.path = pathlib.Path(path) if path else DB_PATH
        self.data: dict | None = None
    def load(self) -> dict:
        self.data = _read(self.path)
        return self.data
    def save(self, db: dict | None = None) -> Result:
        try:
            _write(self.path, db if db is not None else (self.data or {}))
        except Exception as e:  # noqa: BLE001 —— 写盘失败回 Result
            return Result(False, None, str(e)[:80])
        return Result(True, 1)
    def uow(self) -> "UnitOfWork":
        return UnitOfWork(self)
class UnitOfWork:
    """工作单元：收集修改，commit 时统一 save（写盘一次）。commit() -> Result（无修改→value 0）。"""
    def __init__(self, repo: Repo | None = None) -> None:
        self._repo = repo if repo is not None else _repo
        self.data = self._repo.load() if self._repo is not None else load()
        self.dirty = False
    def get(self, key, default=None):
        return self.data.get(key, default)
    def set(self, key, value) -> None:
        self.data[key] = value
        self.dirty = True
    def add_error(self, name: str, kind: str, detail: str) -> None:
        add_error(self.data, name, kind, detail)
        self.dirty = True
    def commit(self) -> Result:
        if not self.dirty:
            return Result(True, 0)
        if self._repo is not None:
            return self._repo.save(self.data)
        try:
            save(self.data)
        except Exception as e:  # noqa: BLE001
            return Result(False, None, str(e)[:80])
        return Result(True, 1)
def install_repo(r: Repo | None) -> None:
    """显式注入 Repository（None＝回到模块函数直读 DB_PATH）。"""
    global _repo
    _repo = r
def repo() -> Repo | None:
    """当前注入的 Repository（None＝未注入）。"""
    return _repo
def load() -> dict:
    """读库；注入了 Repository 则走它；否则读 DB_PATH（旧路径）。缺文件/坏 JSON → 空库（结构齐全）。"""
    if _repo is not None:
        return _repo.load()
    return _read(DB_PATH)
def save(db: dict) -> None:
    """写库（注入 Repository 则走它）。"""
    if _repo is not None:
        _repo.save(db)
        return
    _write(DB_PATH, db)
def unified_dims(db: dict, meta_data: dict | None, name: str) -> dict:
    """R22-02 dims 单源读取：UNIFY_DIMS=False → meta 档案 peer_dims 滚动均值优先（旧路径；缺→database）；True → database 优先。"""
    m = ((meta_data or {}).get(name) or {}).get("dims") or {}
    d = profile(db, name).get("dims") or {}
    return (d or m) if UNIFY_DIMS else (m or d)
def _pkey(g, p) -> str | None:
    per = g.personas.get(p.id) or {}
    return per.get("name")
def _fp(g) -> str:
    if g.get("meta_recorded"):
        return str(g["meta_recorded"])
    deaths = ",".join(f"{d['pid']}:{d['cause']}" for d in g.deaths)
    return f"{g.board_id}|{g.winner}|{g['day']}|{deaths}"
def _update_profile(prof: dict, g, p, won: bool, dims: dict | None) -> None:
    prof["games"] = prof.get("games", 0) + 1
    prof["wins"] = prof.get("wins", 0) + (1 if won else 0)
    prof["roles"] = (prof.get("roles", []) + [p.role])[-10:]
    if dims:
        n = prof.get("dims_n", 0)
        old = prof.get("dims", {})
        prof["dims"] = {k: round((old.get(k, 0) * n + float(dims.get(k, 50))) / (n + 1), 1) for k in DIM_KEYS}
        prof["dims_n"] = n + 1
def record_game(g, result: dict | None = None) -> dict:
    """局终入库（重复指纹不重入）并聚合画像。输入：g、可选复盘结果（含 hard_dims）；输出：库 dict；不抛。"""
    db = load()
    fp = _fp(g)
    if any(x.get("fp") == fp for x in db["games"]):
        return db
    sheriff_name = (g.personas.get(g["sheriff"]) or {}).get("name") if g.get("sheriff") else None
    db["games"].append({
        "fp": fp,
        "board": g.board_id,
        "winner": g.winner,
        "day": g["day"],
        "wolf_strategy": g.get("wolf_strategy"),
        "sheriff": sheriff_name,
        "deaths": [(d["pid"], d["cause"]) for d in g.deaths],
        "players": {str(p.id): {"name": _pkey(g, p), "role": p.role} for p in g.players},
        "knife_targets": [k.get("target") for k in (g.get("knife_results") or [])],
    })
    hd = (result or {}).get("hard_dims") or {}
    for p in g.players:
        k = _pkey(g, p)
        if not k:
            continue
        won = (g.winner == "狼人") == (p.role in config.WOLF_ROLE_NAMES)
        _update_profile(db["profiles"].setdefault(k, {}), g, p, won, hd.get(p.id))
    save(db)
    return db
def profile(db: dict, name: str) -> dict:
    """玩家画像（缺→空 dict）。"""
    return dict(db.get("profiles", {}).get(name, {}))
def profile_line(db: dict, name: str) -> str:
    """画像行文本（C-01 刀口依据／E-03 输入）：同局次数、胜率、近三局角色、九维均分、失误数。"""
    p = db.get("profiles", {}).get(name)
    if not p or not p.get("games"):
        return f"{name}：无历史画像"
    wr = round(100 * p.get("wins", 0) / p["games"])
    roles = "、".join(p.get("roles", [])[-3:]) or "无"
    dims = p.get("dims", {})
    dp = "、".join(f"{k}{dims[k]:.0f}" for k in ("logic", "tactic", "lead") if k in dims)
    errs = sum(1 for e in db.get("errors", []) if e.get("name") == name)
    line = f"{name}：同局{p['games']}次，胜率{wr}%，近三局[{roles}]"
    if dp:
        line += f"，九维均分[{dp}]"
    if errs:
        line += f"，历史失误{errs}次"
    return line
def similar(db: dict, board_id: str, day: int, wolf_strategy: str | None = None, sheriff_name: str | None = None, top_k: int = 3) -> list:
    """相似局面检索：同板 3／同天数 1／同策略 2／同警长人设 2；按分降序取 top_k（0 分不返回）。"""
    scored = []
    for x in db.get("games", []):
        s = (3 if x.get("board") == board_id else 0) + (1 if x.get("day") == day else 0) \
            + (2 if wolf_strategy and x.get("wolf_strategy") == wolf_strategy else 0) \
            + (2 if sheriff_name and x.get("sheriff") == sheriff_name else 0)
        if s:
            scored.append((x.get("fp"), s))
    scored.sort(key=lambda t: -t[1])
    return scored[:top_k]
def few_shot_from_db(db: dict, board_id: str, day: int, wolf_strategy: str | None = None, sheriff_name: str | None = None, top_k: int = 3) -> str:
    """D22-02：相似局面 Top-3 few-shot 行（只作先验；不含他座私密）。输入：库/板/天/可选策略与警长人设；输出：提示串或 ""；不抛。"""
    rows = []
    for fp, _s in similar(db, board_id, day, wolf_strategy, sheriff_name, top_k):
        x = next((g for g in db.get("games", []) if g.get("fp") == fp), None)
        if not x:
            continue
        knifes = x.get("knife_targets") or []
        rows.append(f"{x.get('board')}第{x.get('day')}天·胜方{x.get('winner')}·策略{x.get('wolf_strategy') or '—'}·刀口{knifes[-1] if knifes else '—'}号")
    return ("【相似局面（Top-3，只作先验）】" + "；".join(rows)) if rows else ""
def add_error(db: dict, name: str, kind: str, detail: str) -> dict:
    """AI 失误库追加（kind：解析失败/编造引用/违规投票/结构未达标…）。返回库 dict（不落盘——调用方 save）。"""
    db["errors"].append({"name": name, "kind": kind, "detail": str(detail)[:120]})
    return db
def errors_of(db: dict, name: str) -> list:
    return [e for e in db.get("errors", []) if e.get("name") == name]
def store_persona_samples(db: dict, cards: dict, openers: dict) -> dict:
    """人设卡与开场白样例分库存储（cards: {slug: card}；openers: {name: text}）。"""
    db["personas"].update(cards)
    db["openers"].update(openers)
    return db
def openers_of(db: dict, name: str) -> str:
    return str(db.get("openers", {}).get(name, ""))
def basis_for(db: dict, g) -> dict:
    """刀口决策依据：每个 AI 座位的画像行（人类座位无档案→空串）。返回 {pid: 画像行}。"""
    out = {}
    for p in g.players:
        k = _pkey(g, p)
        out[p.id] = profile_line(db, k) if k else ""
    return out
def record_lessons_stats(db: dict, store) -> dict:
    """D22-05：知识仓概览入画像库（观察数据 db["lessons_stats"]：按 status/kind 计数）。不落盘（调用方 save）。"""
    st = {"learning": 0, "validated": 0, "stale": 0, "by_kind": {}}
    for x in getattr(store, "lessons", []) or []:
        st[x.status if x.status in st else "learning"] = st.get(x.status, 0) + 1
        st["by_kind"][x.kind] = st["by_kind"].get(x.kind, 0) + 1
    db["lessons_stats"] = st
    return st
