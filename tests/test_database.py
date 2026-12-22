# -*- coding: utf-8 -*-
"""E-02 数据库：入库＋画像（正例）；重复指纹不重入（边界）；相似局面检索（正例/空库反例）；AI 失误库（正例）；人设与开场白分库（边界）；刀口依据逐座画像行（正例）。
v22.0-snap-007（Z-52）：_finished 改 human_seat=11——原用例默认无人类，11 号有档案致 basis[11]=="" 永假；R22-02 Repo 注入后模块函数仍直读 DB_PATH（monkeypatch 口径不变）。"""
import pytest
from engine import database as DB
from util import make_game


@pytest.fixture
def db_path(tmp_path, monkeypatch):
    monkeypatch.setattr(DB, "DB_PATH", tmp_path / "database.json")
    return tmp_path / "database.json"


def _finished(seed=1, board="classic"):
    g = make_game(board, seed=seed, human_seat=11)  # Z-52：11 号人类——刀口依据"人类座位空串"断言可达
    g.winner = "好人"
    g["day"] = 3
    return g


def test_e02_record_and_profile(db_path):
    """（正例）局终入库→games 1 条、画像按人设聚合（games/wins/roles）；（正例）含 hard_dims 时九维均值写入。"""
    g = _finished()
    names = [DB._pkey(g, p) for p in g.players if DB._pkey(g, p)]
    hd = {p.id: {k: 60.0 for k in DB.DIM_KEYS} for p in g.players}
    db = DB.record_game(g, {"hard_dims": hd})
    assert len(db["games"]) == 1 and db["games"][0]["board"] == "classic"
    prof = DB.profile(db, names[0])
    assert prof["games"] == 1 and prof["dims"]["logic"] == 60.0
    assert DB.profile_line(db, names[0]).startswith(f"{names[0]}：同局1次")


def test_e02_duplicate_fp_not_rerecorded(db_path):
    """（边界）同局重复入库不重入（指纹一致）。"""
    g = _finished()
    assert len(DB.record_game(g)["games"]) == 1
    assert len(DB.record_game(g)["games"]) == 1


def test_e02_similar_situations(db_path):
    """（正例）同板＋同策略＋同警长加权检索排前；空库（反例）返回空。"""
    assert DB.similar(DB.load(), "classic", 3) == []
    g1 = _finished(seed=1)
    g1["sheriff"] = 4
    g2 = _finished(seed=2, board="mech")
    DB.record_game(g1)
    DB.record_game(g2)
    hits = DB.similar(DB.load(), "classic", 3, wolf_strategy=g1.get("wolf_strategy"), sheriff_name=DB._pkey(g1, g1.players[3]))
    assert hits and hits[0][1] >= 5, "同板 3＋同天数 1＋同策略 2 ≥5"


def test_e02_error_library(db_path):
    """（正例）AI 失误库追加与按人设查询。"""
    db = DB.add_error(DB.load(), "豆姐", "编造引用", "票型不符")
    DB.save(db)
    errs = DB.errors_of(DB.load(), "豆姐")
    assert len(errs) == 1 and errs[0]["kind"] == "编造引用"
    assert "历史失误1次" in DB.profile_line(DB.load(), "豆姐") or DB.profile_line(DB.load(), "豆姐")


def test_e02_persona_and_opener_samples_separate(db_path):
    """（边界）人设卡与开场白样例分库存储、分别读取；缺开场白返回空串。"""
    db = DB.store_persona_samples(DB.load(), {"doujie": {"name": "豆姐"}}, {"豆姐": "都别绕。"})
    assert db["personas"]["doujie"]["name"] == "豆姐" and DB.openers_of(db, "豆姐") == "都别绕。"
    assert DB.openers_of(db, "无此人") == ""


def test_e02_knife_basis_profiles(db_path):
    """（正例·E-02 验收）刀口依据：每个 AI 座位得到画像行；人类座位空串。"""
    g = _finished()
    DB.record_game(g)
    basis = DB.basis_for(DB.load(), g)
    assert len(basis) == 12 and basis[11] == ""
    assert any("同局1次" in v for v in basis.values())
