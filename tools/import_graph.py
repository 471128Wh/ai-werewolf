# -*- coding: utf-8 -*-
"""R22-04 导入图适应度 checker（v22.0-snap-007，P1）：AST 解析 import 边、循环依赖清零核、engine 不反向 import agents、路径表。
契约（零 LLM、不抛）：
- imports_of(path) -> set[(module, names)]：import X／from X import a,b（相对本地包解析到模块粒度）。
- build_graph(include_tests=False) -> {module: sorted[top-package…]}：模块级图，依赖统一归一到顶层包（Z-65：原 sub-module 名与包级禁边比较恒假）。
- package_graph(include_tests=False) -> {package: sorted[packages]}：包级聚合（禁边核与循环核作用于此）。
- path_table() -> {路径: [模块粒度导入]}；cycles(graph) -> [(a, b)]（包级互引）。
- check() -> list[str]：①包级循环 ②禁边（engine 不 import agents/web/scripts/tests；agents 不 import web/scripts/tests；web/scripts/tools 不 import tests）。
- main：打印路径表与错误；有错 exit 1。
零行为变化：只读 checker，不移动文件（包结构重整按"路径表＋checker"最小可逆版交付）。"""
from __future__ import annotations
import ast
import pathlib
import sys
ROOT = pathlib.Path(__file__).resolve().parents[1]
PACKAGES: tuple = ("engine", "agents", "web", "scripts", "tools", "config", "tests")
FORBIDDEN_EDGES: tuple = (("engine", "agents"), ("engine", "web"), ("engine", "scripts"), ("agents", "web"), ("agents", "scripts"), ("engine", "tests"), ("agents", "tests"), ("web", "tests"), ("scripts", "tests"), ("tools", "tests"))
def _top(name: str) -> str:
    return name.split(".")[0]
def _module_name(path: pathlib.Path) -> str:
    rel = path.relative_to(ROOT).with_suffix("")
    parts = rel.parts
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)
def _resolve(name: str) -> str | None:
    return name if name.split(".")[0] in PACKAGES else None
def imports_of(path: pathlib.Path) -> set:
    """文件级导入边（模块粒度）。输入：路径；输出：{(模块, 名字)}；不抛。"""
    out: set = set()
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 —— 语法错文件按无边处理（ruff/CI 另抓）
        return out
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            for a in n.names:
                m = _resolve(a.name)
                if m:
                    out.add((m, ""))
        elif isinstance(n, ast.ImportFrom) and n.module and n.level == 0:
            m = _resolve(n.module)
            if m:
                for a in n.names:
                    out.add((_resolve(f"{n.module}.{a.name}") or m, a.name))
    return out
def _py_files(include_tests: bool):
    for pkg in PACKAGES:
        d = ROOT / pkg
        if not d.exists() or (pkg == "tests" and not include_tests):
            continue
        for p in sorted(d.rglob("*.py")):
            yield pkg, p
def build_graph(include_tests: bool = False) -> dict:
    """模块级图：模块 → 顶层包依赖集合（Z-65 归一；不含自身包）。"""
    graph: dict = {}
    for _pkg, p in _py_files(include_tests):
        mod = _module_name(p)
        deps = {_top(m) for m, _ in imports_of(p)}
        deps.discard(_top(mod))
        graph[mod] = sorted(deps)
    return graph
def package_graph(include_tests: bool = False) -> dict:
    """包级图：包 → 依赖包集合（禁边核与循环核作用于此）。"""
    out: dict = {}
    for mod, deps in build_graph(include_tests).items():
        out.setdefault(_top(mod), set()).update(deps)
    return {k: sorted(v) for k, v in out.items()}
def path_table() -> dict:
    """路径表：文件路径 → 导入边（模块粒度字符串）。"""
    return {str(p.relative_to(ROOT)): sorted({m for m, _ in imports_of(p)}) for _pkg, p in _py_files(True)}
def cycles(graph: dict | None = None) -> list:
    """包级互引（DFS；自环忽略）。"""
    g = graph if graph is not None else package_graph(False)
    found = set()
    for a, deps in g.items():
        for b in deps:
            if a != b and a in g.get(b, []):
                found.add((a, b) if a < b else (b, a))
    return sorted(found)
def check(include_tests: bool = False) -> list:
    """图检查：禁边＋循环（包级）。输入：是否含 tests；输出：错误列表；不抛。"""
    errs: list = []
    pg = package_graph(include_tests)
    for pkg, deps in pg.items():
        for d in deps:
            for a, b in FORBIDDEN_EDGES:
                if pkg == a and d == b:
                    errs.append(f"禁边：{a} → {d}（{a} 不得 import {b}）")
    for a, b in cycles(pg):
        errs.append(f"循环依赖：{a} ↔ {b}")
    return errs
def main() -> int:
    errs = check(False)
    pt = path_table()
    print(f"路径表 {len(pt)} 文件；模块图 {len(build_graph(False))}；包图 {sorted(package_graph(False))}")
    for path, deps in sorted(pt.items())[:40]:
        print(f"{path} → {', '.join(deps) or '—'}")
    if errs:
        print("\n".join(errs))
        return 1
    print("✓ 导入图：无循环、无禁边")
    return 0
if __name__ == "__main__":
    sys.exit(main())
