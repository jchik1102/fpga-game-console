"""Runs all PC tests in parallel and writes their log."""
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def run(name):
    return subprocess.run([sys.executable, "-m", "unittest", "-v", f"tests.{name}"], cwd=ROOT, capture_output=True, text=True)


names = sorted(f.stem for f in (ROOT / "tests").glob("test_*.py"))
with ThreadPoolExecutor() as pool:
    results = list(pool.map(run, names))
total = sum(int(re.search(r"Ran (\d+) test", r.stderr)[1]) for r in results if "Ran " in r.stderr)
bad = [n for n, r in zip(names, results) if r.returncode or "skipped" in r.stderr]
text = "\n".join(r.stderr.strip() for r in results) + f"\n\n{total} tests in {len(names)} files\n" + (f"PC_TESTS_FAIL: {' '.join(bad)}" if bad else "PC_TESTS_PASS") + "\n"
(ROOT / "results/sim/python_tests.log").write_text(text)
print("\n".join(r.stderr[-1500:] for n, r in zip(names, results) if n in bad) + "\n" + "\n".join(text.splitlines()[-2:]))
sys.exit(bool(bad))
