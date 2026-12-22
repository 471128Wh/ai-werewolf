# -*- coding: utf-8 -*-
"""把 snap-007 纯代码全量包（.md）解压成真实文件树。
在仓库根目录执行：python docs/tools/extract_pkg.py（预演）  /  ... --apply（正式落盘）
同一路径后到的版本覆盖先到的。"""
import pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
_args = [a for a in sys.argv[1:] if not a.startswith("--")]
SRC = pathlib.Path(_args[0]) if _args else ROOT / "docs" / "packages" / "snap-007"
APPLY = "--apply" in sys.argv

TOP_DIRS = {"engine", "agents", "scripts", "tools", "web", "tests", "config", "data",
            "personas", "prompts", "docs", ".github"}
ROOT_FILES = {"README.md", "requirements.txt", "requirements.lock", "pyproject.toml", ".bandit.yml",
              "radon.cfg", "conftest.py", "comm.py", ".gitignore"}
BARE_OK = {"README.md", "requirements.lock", ".github/workflows/ci.yml", "docs/architecture.md",
           "docs/assets.md", "docs/changelog.md", "docs/api-freeze.md", "docs/quality-debt.md",
           "docs/over-limit.md", "docs/invariants.md", "docs/index-01/README.md",
           "docs/index-01/01-architecture-精简.md", "docs/index-01/02-adr-一行.md",
           "docs/index-01/03-精简changelog.md"}
BARE_INLINE = {"docs/index-01/01-architecture-精简.md": "基于", "docs/index-01/02-adr-一行.md": "基于",
               "docs/index-01/03-精简changelog.md": "基于", ".github/workflows/ci.yml": "name:"}
PROSE = re.compile(r"^(第\s*\d+\s*[批条包]|首跑必红总清单|首跑顺序|下一条|到场核对)")
HASH_HDR = re.compile(r"^#\s+(?:=+\s*)?([A-Za-z0-9_./-]+\.[A-Za-z0-9]+)(.*)$")
BARE_HDR = re.compile(r"^(\S+?\.[A-Za-z0-9]+)(.*)$")
ANNOT = ("｜", "|", "（", "(", "—", "=")


def ok_path(p):
    if ".." in p or p.startswith(("/", "\\")) or "\\" in p:
        return False
    return ("/" in p and p.split("/")[0] in TOP_DIRS) or p in ROOT_FILES


def header(line):
    m = HASH_HDR.match(line)
    if m and ok_path(m.group(1)):
        return m.group(1), m.group(2)
    m = BARE_HDR.match(line)
    if m and m.group(1) in BARE_OK:
        rest = m.group(2)
        if rest == "" or rest.startswith(" # ") or \
                (m.group(1) in BARE_INLINE and rest.strip().startswith(BARE_INLINE[m.group(1)])):
            return m.group(1), rest
    return None


def md_order(p):
    m = re.search(r"(\d+)\.md$", p.name)
    return int(m.group(1)) if m else 99


files, order, seen, prose_n = {}, [], {}, 0
for md in sorted(SRC.glob("*全量包*.md"), key=md_order):
    lines = md.read_text(encoding="utf-8").splitlines()
    if len(lines) < 20 and md.stat().st_size > 20000:
        print(f"⚠️ {md.name} 只有 {len(lines)} 行却很大——换行可能被压掉了！")
    cur, in_prose = None, False
    for raw in lines:
        line = raw.rstrip("\r")
        if PROSE.match(line):
            in_prose, prose_n = True, prose_n + 1
            continue
        h = header(line)
        if in_prose:
            if not h:
                continue
            in_prose = False
        if h:
            path, rest = h
            if cur and path == cur[0] and not cur[1]:
                cur[1].append(line)
                continue
            if "草案（非包内源文" in rest:
                cur = None
                continue
            cur = (path, [])
            if path not in files:
                order.append(path)
            files[path] = cur[1]
            seen[path] = seen.get(path, 0) + 1
            rest = rest.strip()
            if rest and not rest.startswith(ANNOT):
                cur[1].append(rest)
            continue
        if cur:
            cur[1].append(line)

n_new = n_over = 0
for path in order:
    text = "\n".join(files[path]).rstrip() + "\n"
    dest = ROOT / path
    existed = dest.exists()
    n_over += int(existed)
    n_new += int(not existed)
    print(f"{'覆盖' if existed else '新建'}  {path}  ({text.count(chr(10))} 行)")
    if APPLY:
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open("w", encoding="utf-8", newline="\n") as f:
            f.write(text)

multi = [f"{p}×{n}" for p, n in seen.items() if n > 1]
print(f"\n共 {len(order)} 个文件：新建 {n_new}，覆盖 {n_over}；跳过说明段 {prose_n} 处。")
if multi:
    print("多次出现、以最后一次为准：" + "，".join(multi))
print("已写入。" if APPLY else "（预演，未写入；确认无误后加 --apply）")
