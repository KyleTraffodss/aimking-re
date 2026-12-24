#!/usr/bin/env python3
"""Run every AimKing offline regression, benchmark, and Monte Carlo audit."""
from pathlib import Path
import subprocess
import sys

TESTS_DIR = Path(__file__).resolve().parent
SUITES = [
    "build_cache_audit.py",
    "v24_unknown_veto_audit.py",
    "v23_apex_audit.py",
    "v22_human_audit.py",
    "v21_ultimate_audit.py",
    "v20_smart_audit.py",
]


def main() -> int:
    for name in SUITES:
        script = TESTS_DIR / name
        print(f"=== Running {name} ===", flush=True)
        res = subprocess.run([sys.executable, str(script)])
        if res.returncode != 0:
            print(f"[FAIL] {name} exited with code {res.returncode}", file=sys.stderr)
            return res.returncode
    print("[OK] All 6 audit suites passed (build-cache + v24_unknown_veto + v23 + v22 + v21 + v20).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
