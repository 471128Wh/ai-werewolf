# -*- coding: utf-8 -*-
"""一键体检：自动备份 → 基线测试 → 字段审计 → 变异测谎 → 恢复校验 → 出报告
用法：python 一键体检.py"""
import datetime
import hashlib
import pathlib
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent
REPORT = []


def log(tag, msg):
    print(f"[{tag}] {msg}")
    REPORT.append(f"[{tag}] {msg}")


def run(cmd):
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def snapshot():
    """给所有源文件拍指纹，最后校验有没有被完整恢复"""
    fps = {}
    for d in ("engine", "agents", "web"):
        p = ROOT / d
        if p.exists():
            for f in p.rglob("*.py"):
                fps[str(f.relative_to(ROOT))] = hashlib.md5(f.read_bytes()).hexdigest()
    return fps


def main():
    # ── 1. 自动备份（复制文件夹，无需 git）──
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    bak = ROOT.parent / f"项目备份_{stamp}"
    shutil.copytree(ROOT, bak,
                    ignore=shutil.ignore_patterns("__pycache__", ".git", "项目备份*"))
    log("1备份", f"整个项目已复制到 {bak}")

    before = snapshot()

    # ── 2. 基线测试（全部单测）──
    code, out = run([sys.executable, "-m", "pytest", "tests/", "-q"])
    tail = out.strip().splitlines()[-1] if out.strip() else "无输出"
    log("2基线测试", tail if code == 0 else f"❌ 有失败或报错：{tail}")

    # ── 3. 字段审计（可选，脚本不存在就跳过）──
    if (ROOT / "scripts" / "audit_keys.py").exists():
        code, out = run([sys.executable, "scripts/audit_keys.py"])
        tail = out.strip().splitlines()[-1] if out.strip() else "无输出"
        log("3字段审计", tail)
    else:
        log("3字段审计", "scripts/audit_keys.py 不存在，跳过")

    # ── 4. 变异测谎（可选，脚本不存在就跳过）──
    if (ROOT / "scripts" / "mutation_check.py").exists():
        code, out = run([sys.executable, "scripts/mutation_check.py"])
        lines = [l for l in out.strip().splitlines() if l.strip()]
        log("4变异测谎", lines[-1] if lines else "无输出")
    else:
        log("4变异测谎", "scripts/mutation_check.py 不存在，跳过（可先跑前三项）")

    # ── 5. 恢复校验 ──
    after = snapshot()
    changed = [k for k in before if before.get(k) != after.get(k)]
    log("5恢复校验", "✓ 所有源文件完整恢复" if not changed
        else f"❌ 这些文件未恢复，请从备份复制回来：{changed}")

    print("\n" + "=" * 20 + " 体检报告（全选复制发给我） " + "=" * 20)
    print("\n".join(REPORT))


if __name__ == "__main__":
    main()
