"""Run the local EasyOffer regression suites from a standalone checkout."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os
import subprocess
import sys


def main():
    root = Path(__file__).resolve().parents[1]
    test = root / "test"
    commands = [
        [sys.executable, "-B", "-X", "utf8", str(path)]
        for path in sorted(test.glob("*.py"))
        if path.name not in {"regression_support.py", "run_all.py"}
    ] + [["node", str(path)] for path in sorted(test.glob("*.mjs")) if path.name != "helpers.mjs"]
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"}

    def run(command):
        name = Path(command[-1]).name
        if name.startswith(("cross_", "audit_current_")):
            command = [*command, "--repo", str(root)]
        try:
            result = subprocess.run(command, cwd=root, env=env, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, encoding="utf-8", errors="replace", timeout=300)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return False, f"FAIL {name}\n{exc}"
        if result.returncode:
            return False, f"FAIL {name}\n{result.stdout}"
        return True, f"PASS {name}"

    with ThreadPoolExecutor(max_workers=2) as pool:
        passed = 0
        for ok, message in pool.map(run, commands):
            passed += ok
            print(message, flush=True)
    print(f"{passed} suites passed, {len(commands) - passed} failed")
    return int(passed != len(commands))


if __name__ == "__main__":
    sys.exit(main())
