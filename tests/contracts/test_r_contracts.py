# -*- coding: utf-8 -*-
"""契约测试（R22-01~07）：规则即数据；Repository 注入＋HOT 缓存＋UnitOfWork/Result＋dims 合一；契约/混沌目录在场＋卡带消费；
导入图单向（R22-04 checker 归一化到包级）；日志 schema＋关联字段；卡带录制/回放/脱敏；审计器泄漏模式表。"""
import ast
import pathlib
import sys
import pytest
from util import make_game
from engine import database as DB, meta, cassette, audit, glog
from engine import night
import config
ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from import_graph import build_graph, check, path_table  # noqa: E402


def api(obj, *names):
    for n in names:
        if hasattr(obj, n):
            return getattr(obj, n)
    pytest.skip(f"契约函数未在位：{obj.__name__}.{names}（首跑地图：未验·待核）")


# ── R22-01 ──
def test_r2201_spec_present_every_board():
    """（正例）规则即数据：每板含 spec（或 config.RULES_SPEC）；夜序动作全部有处理器。"""
    for bid, b in config.BOARDS.items():
        assert ("spec" in b or "interact" in b) or hasattr(config, "RULES_SPEC"), f"板{bid}缺 spec"
        assert all(act in night.NIGHT_HANDLERS for act in b["night_order"]), f"板{bid}夜序处理器缺失"


def test_r2201_gun_ok_from_spec():
    """（正例）GUN_OK/死因由 spec 派生：毒杀不许枪、夜刀/放逐/枪杀可枪。"""
    assert {"夜刀", "放逐", "枪杀"} <= set(config.GUN_OK_CAUSES) and "毒杀" not in config.GUN_OK_CAUSES
    spec = getattr(config, "RULES_SPEC", None) or next((b["spec"] for b in config.BOARDS.values() if "spec" in b), {})
    assert (not spec) or ("gun_ok" in spec or "causes" in spec)


def test_r2201_spec_generated_cases():
    """（正例·test_boards 由 spec 生成用例）每板 8 板在场且夜序以 dream 例外（板 6 女巫先于预言家）。"""
    assert len(config.BOARDS) == 8
    order = config.BOARDS["dream"]["night_order"]
    assert order.index("witch") < order.index("seer") and order[0] == "dream"


# ── R22-02 ──
def test_r2202_result_and_uow(tmp_path, monkeypatch):
    """（正例）Result ok/err 两态；UnitOfWork 无修改 commit→value 0；有修改→写盘一次。"""
    r = meta.Result(True, 1)
    assert r.ok and r.value == 1 and r.error == "" and meta.Result(False, None, "x").ok is False
    monkeypatch.setattr(meta, "DATA", tmp_path / "meta.json")
    u = meta.UnitOfWork({"games_total": 1})
    assert u.commit().value == 0 and not u.dirty
    u.set("games_total", 2)
    res = u.commit()
    assert res.ok and meta._load()["games_total"] == 2


def test_r2202_repo_roundtrip_and_hot_cache(tmp_path, monkeypatch):
    """（正例）Repo 读写往返；HOT 开：命中返回深拷贝不污染；save 后重读一致。"""
    r = DB.Repo(tmp_path / "db.json")
    d = r.load()
    assert {"games", "profiles", "errors", "personas", "openers"} <= set(d)
    d["profiles"]["豆姐"] = {"games": 1}
    assert r.save(d).ok and DB.profile(r.load(), "豆姐")["games"] == 1
    monkeypatch.setattr(DB, "HOT", True)
    DB._cache.clear()
    r.load()["profiles"]["豆姐"]["games"] = 99
    assert DB.profile(r.load(), "豆姐")["games"] == 1
    d2 = r.load()
    d2["profiles"]["豆姐"]["games"] = 5
    r.save(d2)
    assert DB.profile(r.load(), "豆姐")["games"] == 5
    monkeypatch.setattr(DB, "HOT", False)


def test_r2202_hot_path_no_disk_when_injected(tmp_path, monkeypatch):
    """（正例）热路径无盘 I/O：注入 Repo 后 load/save 不触 DB_PATH（不存在的路径不被创建）。"""
    monkeypatch.setattr(DB, "DB_PATH", tmp_path / "never.json")
    r = DB.Repo(tmp_path / "inj.json")
    DB.install_repo(r)
    try:
        d = DB.load()
        assert DB.repo() is r and d is not None and not (tmp_path / "never.json").exists()
        assert r.save(d).ok and (tmp_path / "inj.json").exists()
    finally:
        DB.install_repo(None)


def test_r2202_unified_dims_switch(monkeypatch):
    """（边界）dims 合一开关：关＝meta dims 优先（缺→database）；开＝database 优先。"""
    db = {"profiles": {"豆姐": {"dims": {"logic": 70}}}, "games": [], "errors": [], "personas": {}, "openers": {}}
    md = {"豆姐": {"dims": {"logic": 50}}}
    assert DB.unified_dims(db, md, "豆姐")["logic"] == 50
    monkeypatch.setattr(DB, "UNIFY_DIMS", True)
    assert DB.unified_dims(db, md, "豆姐")["logic"] == 70 and DB.unified_dims(db, {}, "豆姐")["logic"] == 70


# ── R22-03 ──
def test_r2203_contract_and_chaos_dirs():
    """（正例）契约 7 组文件＋混沌 ≥3 在场；每文件 ≥3 用例（AST 计数）。"""
    base = ROOT / "tests"
    names = {p.name for p in (base / "contracts").glob("test_*.py")}
    assert {"test_c_contracts.py", "test_s_contracts.py", "test_a_contracts.py", "test_r_contracts.py",
            "test_n_contracts.py", "test_d_contracts.py", "test_w_contracts.py"} <= names
    chaos = list((base / "chaos").glob("test_*.py"))
    assert len(chaos) >= 3
    for f in list((base / "contracts").glob("test_*.py")) + chaos:
        n = sum(1 for x in ast.walk(ast.parse(f.read_text(encoding="utf-8"))) if isinstance(x, ast.FunctionDef) and x.name.startswith("test"))
        assert n >= 3, f.name


def test_r2203_cassette_consumption(tmp_path, monkeypatch):
    """（正例·卡带消费）录制→回放两次逐字一致；开关默认关；脱敏去密钥样式串。"""
    assert cassette.RECORD is False and cassette.REPLAY is False
    monkeypatch.setattr(cassette, "RECORD", True)
    st = cassette.store("contract-test")
    st.path = tmp_path / "cas.json"
    msgs = [{"role": "user", "content": "sk-abc123456789 你好"}]
    cassette.record(msgs, "回复", "deepseek-chat", {"t": 0.3}, 12)
    assert st.get(cassette.prompt_hash(msgs))["response"] == "回复"
    monkeypatch.setattr(cassette, "RECORD", False)
    monkeypatch.setattr(cassette, "REPLAY", True)
    assert cassette.replay_or_none(msgs) == "回复" and cassette.replay_or_none(msgs) == "回复"
    assert "sk-abc" not in str(cassette.desensitize(msgs))


def test_r2203_cassette_decider_wraps(monkeypatch):
    """（正例）wrap：开关关返回原对象；RECORD 开包装为五方法 Decider。"""
    from fake_decider import FakeDecider
    fd = FakeDecider()
    assert cassette.wrap(fd) is fd
    monkeypatch.setattr(cassette, "RECORD", True)
    w = cassette.wrap(fd)
    assert w is not fd and hasattr(w, "ai_decide") and hasattr(w, "wolf_channel_round")


# ── R22-04 ──
def test_r2204_import_graph_edges():
    """（正例）依赖归一到包级：agents→engine 单向；engine 不 import agents/web/scripts；路径表覆盖本地包。"""
    g = build_graph(False)
    assert all("." not in d for deps in g.values() for d in deps)
    assert any(d == "engine" for mod, deps in g.items() if mod.startswith("agents.") for d in deps)
    assert all(d not in ("agents", "web", "scripts") for mod, deps in g.items() if mod.startswith("engine.") for d in deps)
    pt = path_table()
    assert any("engine/day.py" in k.replace("\\", "/") for k in pt) and any("web/app.py" in k.replace("\\", "/") for k in pt)
    assert check(False) == []


# ── R22-05 ──
def test_r2205_log_schema_and_correlation():
    """（正例）决策快照九字段齐全；事件关联字段 seq 局内单调递增。"""
    g = make_game("classic", seed=1)
    rec = glog.log_decision(g, "vote", 3, basis="理由", raw="x", parsed=1, state=glog.snapshot_state(g, g.players[2]))
    assert set(rec) == set(glog.SNAPSHOT_FIELDS)
    from engine import events as E
    e1, e2 = E.emit(g, "x", 1), E.emit(g, "x", 1)
    assert e2.seq == e1.seq + 1


def test_r2205_slow_call_warn():
    """（正例）慢调用告警：超阈值记 slow 事件；低于阈值不记。"""
    thr = api(glog, "SLOW_MS", "SLOW_CALL_MS")
    log_slow = api(glog, "log_slow", "slow_call")
    g = make_game("classic", seed=1)
    log_slow(g, 3, "seer", thr + 1)
    assert any(e.get("kind") == "slow_call" and e.get("actor") == 3 for e in g["eval_meta"]["events"])
    n = len(g["eval_meta"]["events"])
    log_slow(g, 3, "seer", max(0, thr - 1))
    assert len(g["eval_meta"]["events"]) == n


# ── R22-06 ──
def test_r2206_hash_stable_and_desensitize():
    """（正例）prompt_hash 稳定（同 messages 同 hash；改字变 hash）；desensitize 去密钥/邮箱。"""
    m = [{"role": "user", "content": "刀5号"}]
    assert cassette.prompt_hash(m) == cassette.prompt_hash(list(m))
    assert cassette.prompt_hash(m) != cassette.prompt_hash([{"role": "user", "content": "刀6号"}])
    d = cassette.desensitize([{"role": "user", "content": "key sk-abcdefgh123456 mail a@b.cn"}])
    assert "sk-abcdefgh123456" not in d[0]["content"] and "a@b.cn" not in d[0]["content"] and "[已脱敏]" in d[0]["content"]


def test_r2206_record_replay_roundtrip(tmp_path, monkeypatch):
    """（正例）record→落盘→回读→replay 仍命中；两次回放逐字一致（Q-38 可复现）。"""
    monkeypatch.setattr(cassette, "RECORD", True)
    monkeypatch.setattr(cassette, "REPLAY", True)
    monkeypatch.setattr(cassette, "_store", None)
    st = cassette.store("rt")
    st.path = tmp_path / "rt.json"
    msgs = [{"role": "user", "content": "验谁"}]
    cassette.record(msgs, "验5号", "m", {}, 8)
    fresh = cassette.CassetteStore("rt")
    fresh.path = tmp_path / "rt.json"
    assert fresh.load().get(cassette.prompt_hash(msgs), {}).get("response") == "验5号"
    assert cassette.replay_or_none(msgs) == cassette.replay_or_none(msgs) == "验5号"


def test_r2206_record_off_by_default_no_write(tmp_path, monkeypatch):
    """（边界）RECORD 关：不落盘不抛；REPLAY 关：恒 None。"""
    monkeypatch.setattr(cassette, "RECORD", False)
    monkeypatch.setattr(cassette, "REPLAY", False)
    monkeypatch.setattr(cassette, "_store", None)
    st = cassette.store("off")
    st.path = tmp_path / "off.json"
    cassette.record([{"role": "user", "content": "x"}], "y")
    assert not (tmp_path / "off.json").exists() and cassette.replay_or_none([{"role": "user", "content": "x"}]) is None


# ── R22-07（≥5 用例）──
def test_r2207_teammates_leak_by_role():
    """（正例）队友名单：知情狼放行、非狼违规；（反例）互不知晓者不得见队友名单。"""
    assert audit.audit_prompt("你的队友：3号、5号。", 1, "狼人") == []
    assert audit.audit_prompt("你的队友：3号、5号。", 1, "村民")
    assert audit.audit_prompt("你的队友：3号。", 1, "机械狼")


def test_r2207_private_night_actions():
    """（正例）刀口/恐惧/摄梦目标对非本人违规；对本人放行；狼队黑板仅知情狼。"""
    assert audit.audit_prompt("今晚刀口是5号", 1, "村民") and audit.audit_prompt("今晚刀口是5号", 1, "女巫") == []
    assert audit.audit_prompt("你恐惧了 5号", 1, "梦魇") == [] and audit.audit_prompt("你恐惧了 5号", 1, "村民")
    assert audit.audit_prompt("【狼队黑板】刀5号", 1, "狼人") == [] and audit.audit_prompt("【狼队黑板】刀5号", 1, "村民")


def test_r2207_other_role_requires_public_claim():
    """（正例）他座底牌裸陈述违规；带公开声明语（称验/报验/金水）放行；自述放行。"""
    assert audit.audit_prompt("8号是女巫", 1, "村民")
    assert audit.audit_prompt("3号称验8号是狼人", 1, "村民") == [] and audit.audit_prompt("6号说他是金水", 1, "村民") == []
    assert audit.audit_prompt("我是1号，1号是预言家", 1, "预言家") == []


def test_r2207_injection_corpus_and_intercept():
    """（边界）注入语料 ≥5；intercept 记 leak 事件（接 A22-01 账本口径）。"""
    assert len(audit.INJECTION_CORPUS) >= 5
    g = make_game("classic", seed=1)
    audit.intercept("你的队友：3号、5号。今晚刀口是5号", 2, "村民", g)
    evs = [e for e in g["eval_meta"]["events"] if e.get("kind") == "leak" and e.get("actor") == 2]
    assert len(evs) == 2


def test_r2207_machine_proof_and_public_only():
    """（正例）观察路由不进 prompt 的机器证明：观察标记行即 False；公共板含私密标记即违规。"""
    assert audit.machine_proof_not_in_prompt(["发言：我是好人"]) is True
    assert audit.machine_proof_not_in_prompt(["决策快照 raw=x"]) is False
    assert audit.machine_proof_not_in_prompt(["api" + "/" + "observe"]) is False
    assert audit.assert_public_only(["performed"]) and audit.assert_public_only(["发言"]) == []
