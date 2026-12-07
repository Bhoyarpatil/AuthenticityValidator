"""Run a pytest target N times and report the raw pass/fail count (uses real exit codes)."""
import subprocess
import sys

target = sys.argv[1] if len(sys.argv) > 1 else "tests/test_p5_reference_template.py"
runs = int(sys.argv[2]) if len(sys.argv) > 2 else 20
passed = failed = 0
for i in range(1, runs + 1):
    p = subprocess.run([sys.executable, "-m", "pytest", target, "-q"], capture_output=True, text=True)
    lines = [ln for ln in p.stdout.splitlines() if " passed" in ln or " failed" in ln or " error" in ln]
    print(f"run {i:02d} exit={p.returncode} :: {lines[-1].strip() if lines else '(no summary)'}", flush=True)
    if p.returncode == 0:
        passed += 1
    else:
        failed += 1
print(f"LOOP RESULT: target={target} runs={runs} pass={passed} fail={failed}")
sys.exit(1 if failed else 0)

