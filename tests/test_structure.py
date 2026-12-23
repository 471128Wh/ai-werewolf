# -*- coding: utf-8 -*-
"""结构测试：① AST 断言 settled.append 宿主语句不在任何 if 块内＋全文件恰 1 处 ② README 金丝雀条数与 len(MUTATIONS) 双向机器核对（A-01）＋金丝雀锚点静态可解析 ③ None 契约与源码级不变量 ④ E-04 金丝雀脚本结构（先全量绿再逐突变、不用 -x）。
v21.0 A-01：test_readme_canary_count_matches 删除 len(MUTATIONS)==42 硬编码——计数单源＝MUTATIONS；新增 test_mutation_anchors_resolve。
v21.0 snap-004 返工 4：＋P-04 smoke 走到投票断言在场核＋B-73 README 文件计数核；＋S-01；＋B-87。
v22.0-snap-007（Z-07）：b73 不再写死 99/35——README 数字读出后与树实数核对（README 按补齐后实数）；口径排除首跑录制件 tests/golden、tests/cassettes（运行态）。
＋R22-04：tools.import_graph.check() 清洁（无循环、无禁边）；＋tests/contracts、tests/chaos 目录在场（契约测试与混沌测试登记）。"""
import ast
import inspect
import pathlib
import re
ROOT = pathlib.Path(__file__).resolve().parents[1]
def _settle_ast():
    return ast.parse((ROOT / "engine" / "settle.py").read_text(encoding="utf-8"))
def test_settled_append_not_nested_in_if():
    """P0-2 永久免疫：settled.append 宿主语句父节点必须是 while。"""
    tree = _settle_ast()
    src = (ROOT / "engine" / "settle.py").read_text(encoding="utf-8")
    assert src.count("settled.append((p, e))") == 1, "全文件恰 1 处"
    hosts = [n for n in ast.walk(tree) if isinstance(n, ast.Expr) and isinstance(n.value, ast.Call) and isinstance(n.value.func, ast.Attribute) and n.value.func.attr == "append" and isinstance(n.value.func.value, ast.Name) and n.value.func.value.id == "settled"]
    assert len(hosts) == 1
    class _V(ast.NodeVisitor):
        def __init__(self):
            self.parents = {}
        def generic_visit(self, node):
            for child in ast.iter_child_nodes(node):
                self.parents[child] = node
            super().generic_visit(node)
    v = _V()
    v.visit(tree)
    parent = v.parents.get(hosts[0])
    assert isinstance(parent, ast.While), \
        f"宿主语句父节点是 {type(parent).__name__}，不是 while"
def test_readme_canary_count_matches():
    """A-01：README 金丝雀条数 ↔ len(MUTATIONS) 双向核（计数单源＝MUTATIONS；无硬编码数字）。"""
    import sys
    sys.path.insert(0, str(ROOT / "scripts"))
    from mutation_check import MUTATIONS
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    m = re.search(r"(\d+)\s*条金丝雀", readme)
    assert m, "README 必须写明金丝雀条数"
    assert int(m.group(1)) == len(MUTATIONS), \
        f"README 写 {m.group(1)} 条，实际 {len(MUTATIONS)} 条——文档漂移"
def test_mutation_anchors_resolve():
    """A-01：每条金丝雀锚点对当前树静态可解析（文件存在且 old 子串在位）——锚点失配当场红。"""
    import sys
    sys.path.insert(0, str(ROOT / "scripts"))
    from mutation_check import MUTATIONS
    missing = []
    for rel, old, _new, desc, _tests in MUTATIONS:
        path = ROOT / rel
        if not path.exists():
            missing.append(f"{desc}: 文件不存在 {rel}")
            continue
        src = path.read_text(encoding="utf-8")
        if old not in src:
            missing.append(f"{desc}: 锚点未找到 {rel}")
        elif src.count(old) != 1: # B16：锚点必须唯一——脚本 replace(old, new, 1) 只改第一处，双胞胎行会打偏
            missing.append(f"{desc}: 锚点出现 {src.count(old)} 次（双胞胎行）{rel}")
    assert not missing, "金丝雀锚点失配：\n" + "\n".join(missing)
def test_mutation_script_structure():
    """E-04：先全量基线绿再逐突变；逐突变不用 -x；分母=len(MUTATIONS)。"""
    src = (ROOT / "scripts" / "mutation_check.py").read_text(encoding="utf-8")
    assert '"-m", "pytest", "-q", "tests/"' in src, "必须先跑全量基线"
    assert "base.returncode != 0" in src and "sys.exit(2)" in src
    assert '"-m", "pytest", "-q", *tests' in src, "逐突变跑定向测试"
    assert '"-x"' not in src, "E-04：逐突变不得用 -x"
    assert "len(MUTATIONS)" in src, "分母必须取 len(MUTATIONS)"
def test_lvp_none_render_report(monkeypatch, tmp_path):
    """LVP 空缺（None）时 render_report 不崩且显示'空缺'。"""
    from engine import meta, review
    monkeypatch.setattr(meta, "DATA", tmp_path / "m.json")
    r = {"mvp": 1, "svp": 2, "lvp": None, "lvp_note": "LVP 需≥2票才生效（4号仅 1 张 LVP 票）", "counts": {"mvp": {1: 5}, "svp": {2: 3}, "lvp": {}}, "borda": {1: 9, 2: 6}, "abstain": {}}
    out = review.render_report(r, {1: "豆姐", 2: "老K"})
    assert "空缺" in out and "仅 1 张" in out
def test_knife_none_no_none_text():
    """女巫提示 knife=None 不再显示'None号'（源码级断言）。"""
    src = (ROOT / "engine" / "night_witch.py").read_text(encoding="utf-8") # 结构分层：女巫四函数在 night_witch
    assert "今晚无人被刀" in src
    assert "if (knife and knows_knife)" in src
def test_g3_double_guard_settlement_gate():
    """G-3：结算闸守卫在位（带走自己被结算层拦截——金丝雀锚点行）。"""
    src = (ROOT / "engine" / "exile_duel.py").read_text(encoding="utf-8") # 结构分层：_detonate 在 exile_duel
    assert "and take_target != p.id:" in src
# ── v21.0 收口批 1d-11 ──
def test_p04_smoke_vote_assertion_present():
    """P-04（B-25）：smoke '白天走到投票'断言在场。"""
    src = (ROOT / "scripts" / "smoke.py").read_text(encoding="utf-8")
    assert "voted >= 1" in src and "防假绿" in src
def test_b73_readme_counts_match_tree():
    """B-73（口径 A，v22 Z-07）：README 'tests/ N 文件'＝tests/*.py 顶层实数；'N 文件（b73 口径'＝项目文件数——
    不含 docs/、data/、运行态/备份（含首跑录制件 tests/golden、tests/cassettes）。数字改由 README 读出再与树核对（不写死 99/35）。"""
    skip = {"__pycache__", ".pytest_cache", "docs", ".git", "data", ".venv", "venv", "node_modules", "golden", "cassettes"}
    files = [p for p in ROOT.rglob("*") if p.is_file() and not any(part in skip for part in p.relative_to(ROOT).parts) and p.suffix not in (".bak", ".pyc", ".pyo") and p.name not in (".DS_Store", "MANIFEST.md", "HANDOFF.md")]
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    m = re.search(r"(\d+)\s*文件（b73 口径", readme)
    assert m, "README 目录头必须写'N 文件（b73 口径…）'"
    assert int(m.group(1)) == len(files), f"README 写 {m.group(1)} 文件，树实数 {len(files)}——按补齐后实数同步（Z-07）"
    tm = re.search(r"tests/ (\d+) 文件", readme)
    assert tm, "README 必须写明 tests/ 顶层文件数"
    assert int(tm.group(1)) == len(list((ROOT / "tests").glob("*.py"))), "tests/ 顶层 .py 实数与 README 不一致"
# ── v21.0 snap-004（返工层顺手修核）──
def test_s01_smoke_extension_reachable():
    """S-01：smoke 防烂局分支条件可达（原 `g["day"] < 6` 主循环后恒假——死码）。"""
    src = (ROOT / "scripts" / "smoke.py").read_text(encoding="utf-8")
    assert 'g["day"] < config.MAX_GAME_DAYS' in src and 'g["day"] < 6' not in src
def test_b87_annotations_present():
    """B-87（返工 5）：parse 三公共函数／types.domain_of／day 四函数签名带参数与返回注解。"""
    from engine import parse, day, types
    for fn in (parse.is_negated, parse.negates, parse.parse_seat, types.domain_of, day._detonate, day._finish_exile, day._check_vote_reason, day._vote_round):
        sig = inspect.signature(fn)
        for name, p in sig.parameters.items():
            if name == "comm":  # 通道协议对象（Comm/RecComm/None）不标类型
                continue
            assert p.annotation is not inspect.Parameter.empty, f"{fn.__name__}:{name} 缺参数注解"
        assert sig.return_annotation is not inspect.Signature.empty, f"{fn.__name__} 缺返回注解"
    assert "- 类型注解（B-71）：is_negated/negates/parse_seat 参数与返回注解齐全" not in (inspect.getdoc(parse) or "")
# ── v22.0-snap-007 ──
def test_r2204_import_graph_clean():
    """R22-04：导入图清洁——无包级循环、无禁边（engine 不反向 import agents/web/scripts；生产模块不 import tests）；路径表非空。"""
    import sys
    sys.path.insert(0, str(ROOT / "tools"))
    from import_graph import check, path_table, build_graph
    assert check(False) == [], check(False)
    assert path_table() and build_graph(False)
def test_contracts_and_chaos_dirs_present():
    """契约测试与混沌测试目录在场（附录 E：tests/contracts/、tests/chaos/）；每目录至少 1 个 test_ 文件。"""
    for d in ("contracts", "chaos"):
        files = list((ROOT / "tests" / d).glob("test_*.py"))
        assert files, f"tests/{d}/ 缺契约/混沌测试"
