# -*- coding: utf-8 -*-
"""测试公共夹具：每测注入 FakeDecider＋跨局档案 tmp 隔离。"""
import sys
import pathlib
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
import pytest  # noqa: E402
from engine import ports, meta  # noqa: E402
from fake_decider import FakeDecider  # noqa: E402
@pytest.fixture(autouse=True)
def fake_env(tmp_path, monkeypatch):
    """每测：假决策器注入＋跨局档案隔离到 tmp_path。"""
    f = FakeDecider()
    ports.install_fake(f)
    monkeypatch.setattr(meta, "DATA", tmp_path / "meta.json")
    yield f
    ports.reset()
