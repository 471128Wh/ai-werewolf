# -*- coding: utf-8 -*-
"""门面拆分工具（结构分层 v22.1）：把模块里的若干顶层名逐字搬到新模块，旧文件留门面转出全部名字。

用法（块里）：
    from tools.facade_split import split, rd, wr
    out, fac_text, new_texts = split("engine/xxx.py", [(新模块名, 模块文档, [顶层名, ...])])
    out：{路径: (文本, 是否 CRLF)}——调用方核对完锚点与护栏测试后自己落盘；fac_text／new_texts 供核对。
保证：原文逐字搬运（不重写函数体）；编译／未定义名／不含 global 三道自检，任一不过即 SystemExit、不落盘；
     搬走代码用到、且在门面里用 global 重绑的变量 → 自动生成 *_fac() 访问器（调用时读门面，重绑后立刻生效）。
未定义名口径（偏宽松）：名字在模块任一作用域被绑定（参数／局部／import／赋值／闭包）即算已定义——
     宁漏报不误报；漏网的由全量测试与 import 时执行兜底。"""
import ast
import builtins
import io
import symtable
import tokenize

__all__ = ["split", "rd", "wr", "gnames_of"]


def rd(p):
    return open(p, encoding="utf-8", newline="").read()


def wr(p, text, crlf):
    open(p, "w", encoding="utf-8", newline="").write(text.replace("\n", "\r\n") if crlf else text)


def undefined(txt, name):
    tables = []

    def collect(tb):
        tables.append(tb)
        for c in tb.get_children():
            collect(c)

    try:
        collect(symtable.symtable(txt, name, "exec"))
    except SyntaxError as e:
        raise SystemExit(f"!! {name} 语法错误 行{e.lineno}——未写任何文件")
    defined = {"__name__", "__file__"}
    for tb in tables:
        for s in tb.get_symbols():
            if s.is_local() or s.is_parameter() or s.is_imported() or s.is_free() or s.is_nonlocal() or s.is_assigned():
                defined.add(s.get_name())
    miss = set()
    for tb in tables:
        for s in tb.get_symbols():
            if s.is_global() and not s.is_assigned() and s.get_name() not in defined and not hasattr(builtins, s.get_name()):
                miss.add(s.get_name())
    return miss


def names_of(n):
    if isinstance(n, (ast.FunctionDef, ast.ClassDef)):
        return [n.name]
    if isinstance(n, ast.Assign):
        tgts = n.targets[0].elts if isinstance(n.targets[0], ast.Tuple) else [n.targets[0]]
        return [t.id for t in tgts if isinstance(t, ast.Name)]
    if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name):
        return [n.target.id]
    return []


def replace_name_in_code(text, name, new):
    rows = text.split("\n")
    try:
        hits = [(tk.start[0] - 1, tk.start[1]) for tk in tokenize.generate_tokens(io.StringIO(text + "\n").readline) if tk.type == tokenize.NAME and tk.string == name]
    except tokenize.TokenError:
        hits = []
    for r, c in sorted(hits, reverse=True):
        rows[r] = rows[r][:c] + new + rows[r][c + len(name):]
    return "\n".join(rows), len(hits)


def lazy_imports(text, names, facmod):
    t = ast.parse(text)
    L = text.split("\n")
    ins = []
    for n in t.body:
        if isinstance(n, ast.FunctionDef):
            need = sorted({x.id for x in ast.walk(n) if isinstance(x, ast.Name) and x.id in names})
            if not need:
                continue
            first = n.body[0]
            doc = isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str)
            ins.append((first.end_lineno if doc else first.lineno - 1, n.name, need))
    for ln, name, need in sorted(ins, reverse=True):
        L.insert(ln, " from " + facmod + " import " + ", ".join(need) + " # 门面：调用时取，避免循环 import")
    return "\n".join(L), [(nm, nd) for _, nm, nd in ins]


def gnames_of(nodes):
    return sorted({x for n in nodes for g in ast.walk(n) if isinstance(g, ast.Global) for x in g.names})


def split(src_path, moves):
    src_path = src_path.replace("\\", "/")
    raw = rd(src_path)
    crlf = "\r\n" in raw
    s = raw.replace("\r\n", "\n")
    L = s.split("\n")
    t = ast.parse(s)
    imps = [i for i in t.body if isinstance(i, (ast.Import, ast.ImportFrom))]
    if not imps:
        raise SystemExit(f"!! {src_path} 没有 import 行，门面插桩位置未知——停")
    last_imp = imps[-1]
    imp_text = "\n".join("\n".join(L[i.lineno - 1:i.end_lineno]) for i in imps)
    pkg, fname = src_path.rsplit("/", 1)
    facmod = pkg + "." + fname[:-3]
    top = {x: n for n in t.body for x in names_of(n)}
    owner = {}
    for new, doc, names in moves:
        for x in names:
            if x not in top:
                raise SystemExit(f"!! {src_path} 里没有顶层名 {x}")
            for y in names_of(top[x]):
                owner[y] = new
    gnodes = gnames_of(t.body)
    acc = {}

    def accessors(body):
        refs = sorted({x.id for x in ast.walk(ast.parse(body)) if isinstance(x, ast.Name) and x.id in gnodes})
        for v in refs:
            if v in acc:
                continue
            node = top.get(v)
            if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name) and node.lineno == node.end_lineno:
                rhs = L[node.lineno - 1].split("=", 1)[1]
            elif isinstance(node, ast.AnnAssign) and node.value is not None and node.lineno == node.end_lineno:
                rhs = " " + ast.get_source_segment(s, node.value)
            else:
                raise SystemExit(f"!! 搬移段引用带 global 的名字 {v}，但它不是单行模块变量——停")
            fn = "_" + v.strip("_").lower() + "_fac"
            dflt = "_" + v.strip("_").upper() + "_DEFAULT"
            if fn in top or dflt in top or fn in {a for a, _ in acc.values()} or dflt in {a for a, _ in acc.values()}:
                raise SystemExit(f"!! 访问器/回退名 {fn}/{dflt} 撞名，停")
            acc[v] = (fn, "\n".join([
                f"{dflt} ={rhs} # 门面 {v} 的副本：仅门面未加载时回退",
                "", "",
                f"def {fn}():",
                f'    """门面 {facmod} 的 {v}（门面里用 global 重绑）：调用时读门面，重绑后立刻生效。"""',
                "    import sys",
                f'    return getattr(sys.modules.get("{facmod}"), "{v}", {dflt})',
                "", "", "",
            ]))
        return refs

    cross = {}
    by_mod = {}
    segs = {}
    for rnd in range(8):
        segs = {new: [] for new, _, _ in moves}
        fac = []
        prev = 0
        for n in t.body:
            text = "\n".join(L[prev:n.end_lineno])
            prev = n.end_lineno
            hit = next((x for x in names_of(n) if x in owner), None)
            if hit:
                segs[owner[hit]].append(text.lstrip("\n"))
                continue
            fac.append(text)
            if n is last_imp:
                fac.append("__FACIMP__")
        fac_text = "\n".join(fac) + "\n" + "\n".join(L[prev:]) + "\n"
        by_mod = {}
        for n in t.body:
            for x in names_of(n):
                if x in owner:
                    by_mod.setdefault(owner[x], []).append(x)
        fac_text = fac_text.replace("__FACIMP__", "\n".join(f"from {pkg}.{m} import {', '.join(ns)} # noqa: F401 门面转出" for m, ns in by_mod.items()))
        gl = gnames_of([top[nm] for nm in owner])
        if gl:
            raise SystemExit(f"!! 搬移的函数含 global {gl}——停")
        changed = False
        cross = {}
        for new, doc, names in moves:
            body = "\n\n\n".join(segs[new]) + "\n"
            for v in accessors(body):
                body, _ = replace_name_in_code(body, v, acc[v][0] + "()")
            miss = undefined(imp_text + "\n" + "".join(a[1] for a in acc.values()) + "\n" + body, new)
            auto = [x for x in sorted(miss) if x in top and x not in owner]
            other = [x for x in sorted(miss) if x in owner and owner[x] != new]
            rest = [x for x in sorted(miss) if x not in top and x not in owner]
            if rest:
                raise SystemExit(f"!! {src_path} → {new}.py 引用了两处都没有的名字 {rest}——未写任何文件")
            if [x for x in auto if x in gnodes]:
                raise SystemExit(f"!! 连带搬移会带走带 global 的名字 {[x for x in auto if x in gnodes]}——停")
            cross[new] = other
            for x in auto:
                for y in names_of(top[x]):
                    if y not in owner:
                        owner[y] = new
                changed = True
                print(f" 连带搬移：{new}.py ← {x}")
        if not changed:
            break
    else:
        raise SystemExit("!! 8 轮未收敛")
    out = {}
    for new, doc, names in moves:
        body = "\n\n\n".join(segs[new]) + "\n"
        reps = []
        for v in accessors(body):
            body, k = replace_name_in_code(body, v, acc[v][0] + "()")
            reps.append(f"{v}→{acc[v][0]}()×{k}")
        body, lazies = lazy_imports(body, cross.get(new, []), facmod)
        text = "# -*- coding: utf-8 -*-\n" + '"""' + doc + '"""\n' + imp_text + "\n" + "".join(a[1] for a in acc.values()) + "\n\n" + body
        try:
            compile(text, new + ".py", "exec")
        except SyntaxError as e:
            raise SystemExit(f"!! {new}.py 语法错误 行{e.lineno}——未写任何文件")
        miss = undefined(text, new + ".py")
        if miss:
            raise SystemExit(f"!! {new}.py 未定义 {sorted(miss)}——未写任何文件")
        out[f"{pkg}/{new}.py"] = (text, crlf)
        print(f"{pkg}/{new}.py：{len(segs[new])} 段 {by_mod[new]}，{text.count(chr(10))} 行；global 访问器 {sorted(acc)}，改写 {reps}；门面惰性 import {lazies}")
    try:
        compile(fac_text, src_path, "exec")
    except SyntaxError as e:
        raise SystemExit(f"!! 门面 {src_path} 语法错误 行{e.lineno}——未写任何文件")
    mf = undefined(fac_text, src_path)
    if mf:
        raise SystemExit(f"!! 门面 {src_path} 未定义 {sorted(mf)}——未写任何文件")
    out[src_path] = (fac_text, crlf)
    print(f"{src_path} 门面：{fac_text.count(chr(10))} 行，转出 {sum(len(v) for v in by_mod.values())} 个名字")
    return out, fac_text, {k: v[0] for k, v in out.items() if k != src_path}
