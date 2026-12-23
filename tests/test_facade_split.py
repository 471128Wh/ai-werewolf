# -*- coding: utf-8 -*-
"""tools/facade_split.py 自检：逐字搬运、门面转出、global 访问器、参数名不被未定义检查误报、含 global 的函数拒搬、CRLF 保留。"""
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.facade_split import split  # noqa: E402

SRC = "\n".join([
    "from __future__ import annotations",
    "import json",
    "FLAG = False",
    "_cache: dict = {}",
    "",
    "",
    "def set_flag(v):",
    "    global FLAG",
    "    FLAG = v",
    "",
    "",
    "def outside(x):",
    "    return json.dumps(x)",
    "",
    "",
    "class Bag:",
    "    def __init__(self, k=3):",
    "        self.rows = []",
    "        self.k = k",
    "",
    "    def pick(self, min_conf=0.0, owner=None):",
    '        return [r for r in self.rows if r.get("c", 0) >= min_conf and r.get("o") == owner][:self.k]',
    "",
    "",
    "def moved(a):",
    "    if FLAG:",
    "        return [x for x in a if x > 1]",
    '    return Bag().pick(owner="x")',
])


def test_split_moves_verbatim_and_adds_accessor(tmp_path):
    p = tmp_path / "probe_mod.py"
    p.write_text(SRC, encoding="utf-8", newline="\r\n")
    out, fac, new = split(str(p), [("probe_part", "探针", ["Bag", "moved"])])
    part, crlf = out["probe_part.py"]
    assert crlf is True and list(new) == ["probe_part.py"]
    assert "def pick(self, min_conf=0.0, owner=None):" in part
    assert "if _flag_fac():" in part and "def _flag_fac():" in part and "_FLAG_DEFAULT = False" in part
    assert "global FLAG" not in part
    assert ".probe_part import Bag, moved  # noqa: F401 门面转出" in fac
    assert "def set_flag" in fac and "global FLAG" in fac and "def outside" in fac and "class Bag" not in fac


def test_split_refuses_function_with_global(tmp_path):
    p = tmp_path / "g_mod.py"
    p.write_text("import json\n\n\ndef f():\n    global X\n    X = json.dumps(1)\n\n\nX = 0\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        split(str(p), [("g_part", "探针", ["f"])])
