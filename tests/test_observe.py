# -*- coding: utf-8 -*-
"""B-01/B-02：观察面板默认全开只读（快照含原文/依据全文、夜聊全文无截断、按座位筛选）；
私密面板仅人类自己（人类底牌行只在人类 private_info 出现一次）；观察数据不进任何提示词（静态 grep）；
日志全窗无 [-200:] 截断。"""
import pathlib
import comm as comm_mod
import web.app as W
from util import make_game
from engine import glog
from agents import prompts
from agents import prompts as P
ROOT = pathlib.Path(__file__).resolve().parents[1]


def _ready(monkeypatch, tmp_path):
    from engine import database as DB
    monkeypatch.setattr(DB, "DB_PATH", tmp_path / "database.json")
    W.GAME = make_game("classic", seed=1)
    W.COMM = comm_mod.Comm()
    return W.app.test_client()


def test_observe_panel_full_text_and_seat_filter(monkeypatch, tmp_path):
    """（正例）观察页 JSON：12 座位、按座位筛选快照、raw/basis 全文、夜聊全文 250 字无截断；（边界）seat 缺省＝全部。"""
    c = _ready(monkeypatch, tmp_path)
    g = W.GAME
    p = g.players[2]  # 3 号
    g["day"] = 1
    glog.log_decision(g, "knife", p.id, basis="夜聊协商；画像:豆姐 同局3次", raw="刀" * 300, parsed=5, state=glog.snapshot_state(g, p))
    g["wolf_channel"].append({"day": 1, "round": 1, "pid": p.id, "text": "夜" * 250})
    d = c.get("/api/observe?seat=3").get_json()
    assert len(d["seats"]) == 12
    assert d["snapshots"] and all(s["actor"] == 3 for s in d["snapshots"])
    assert d["snapshots"][0]["raw"] == "刀" * 300 and "夜聊协商" in d["snapshots"][0]["basis"]
    assert len(d["wolf_channel"][0]["text"]) == 250
    assert len(c.get("/api/observe").get_json()["snapshots"]) == len(glog.query(g))


def test_private_panel_human_only(monkeypatch, tmp_path):
    """（正例）人类私密面板含自己的底牌；（反例）AI 的 private_info 不含人类底牌行。"""
    c = _ready(monkeypatch, tmp_path)
    r = c.get("/api/private").get_json()
    human = W.GAME.players[10]
    assert r["role"] == human.role and ("【你的底牌】" + human.role) in r["private"]
    for q in W.GAME.players:
        if q.human:
            continue
        assert prompts.private_info(W.GAME, q).count("【你的底牌】") == 1


def test_observe_data_never_in_prompts():
    """（静态 grep）engine/agents 任何文件不引用观察路由；web/app.py 不调决策/LLM 对局接口（只读面板）。"""
    for f in list((ROOT / "engine").glob("*.py")) + list((ROOT / "agents").glob("*.py")):
        src = f.read_text(encoding="utf-8")
        assert "api/observe" not in src and "/observe" not in src, f.name
    src = "\n".join(p.read_text(encoding="utf-8") for p in [ROOT / "web" / "app.py", *sorted((ROOT / "web").glob("routes_*.py"))]) # 结构分层：观察路由在蓝图里
    assert "ask_decide" not in src and "call_llm" not in src and "private_info" in src


def test_log_full_window(monkeypatch, tmp_path):
    """B-02：/api/log 返回全部日志（230 行全在，无 [-200:] 截断）。"""
    c = _ready(monkeypatch, tmp_path)
    for i in range(230):
        W.COMM.ui_log(f"行{i}", "sys")
    d = c.get("/api/log").get_json()
    assert len(d["log"]) == 230 and d["log"][0].endswith("行0") and d["log"][-1].endswith("行229")
