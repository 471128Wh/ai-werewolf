# -*- coding: utf-8 -*-
"""测试质检：每个测试文件至少一个断言、无 assert True、无恒真式空断言（AST 扫描：
`X or True`、`if False else True`、常量条件 IfExp——字符串扫描抓不到的写法全部覆盖）、
每个 test 函数必须含 assert 或 pytest.raises。"""
import ast
import pathlib
ROOT = pathlib.Path(__file__).resolve().parents[1]
TESTS = sorted((ROOT / "tests").glob("test_*.py"))


def _test_funcs(tree):
    return [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name.startswith("test")]


def _has_assert(fn):
    for n in ast.walk(fn):
        if isinstance(n, ast.Assert):
            return True
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) \
                and n.func.attr == "raises":
            return True
    return False


def _tautological(expr) -> bool:
    """恒真式检测：Or 链含常量 True / 常量条件 IfExp / 直接 assert True。"""
    for n in ast.walk(expr):
        if isinstance(n, ast.BoolOp) and isinstance(n.op, ast.Or):
            if any(isinstance(v, ast.Constant) and v.value is True for v in n.values):
                return True
        if isinstance(n, ast.IfExp) and isinstance(n.test, ast.Constant):
            return True
    if isinstance(expr, ast.Constant) and expr.value is True:
        return True
    return False


def test_every_test_file_has_assertion():
    for f in TESTS:
        tree = ast.parse(f.read_text(encoding="utf-8"))
        fns = _test_funcs(tree)
        assert fns, f"{f.name} 无测试函数"
        for fn in fns:
            assert _has_assert(fn), f"{f.name}::{fn.name} 无断言"


def test_no_tautological_asserts():
    """恒真断言零容忍：assert True / assert X or True / assert (A if False else True)。"""
    for f in TESTS:
        tree = ast.parse(f.read_text(encoding="utf-8"))
        for n in ast.walk(tree):
            if isinstance(n, ast.Assert):
                assert not _tautological(n.test), \
                    f"{f.name}:{n.lineno} 恒真断言（{ast.unparse(n.test)[:60]}）"
