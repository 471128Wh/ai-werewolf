# -*- coding: utf-8 -*-
"""无源件补写（v3.15 M-10）｜契约来源：ci.yml 第一关（55 键白名单审计）。
审计：STATE_KEYS 与 types.py 七域并集一致；每键恰属一域；越界／缺失非零退出并打印差异。用法：python scripts/audit_keys.py"""
from __future__ import annotations
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from engine.types import STATE_KEYS, _STATE_DOMAINS, domain_of  # noqa: E402


def audit() -> int:
    """返回 0＝一致；1＝有差异（已打印）。"""
    union = set().union(*_STATE_DOMAINS.values())
    missing = sorted(union - set(STATE_KEYS))
    extra = sorted(set(STATE_KEYS) - union)
    orphan = sorted(k for k in STATE_KEYS if domain_of(k) is None)
    dup = sorted(k for k in union if sum(k in s for s in _STATE_DOMAINS.values()) > 1)
    print(f"STATE_KEYS {len(STATE_KEYS)} 键｜七域并集 {len(union)} 键")
    for label, rows in (("缺失（域内有、白名单无）", missing), ("越界（白名单有、域内无）", extra), ("无域键", orphan), ("跨域重复", dup)):
        if rows:
            print(f"{label}: {rows}")
    return 1 if (missing or extra or orphan or dup) else 0


if __name__ == "__main__":
    sys.exit(audit())
