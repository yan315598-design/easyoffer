"""Run the local EasyOffer regression suites from a standalone checkout."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os
import subprocess
import sys


def main():
    root = Path(__file__).resolve().parents[1]
    test = root / "test"
    subprocess.run([sys.executable,"-B",str(root/"tools"/"build_id.py")], cwd=root, check=True)
    suites = (test / 'release-suites.txt').read_text(encoding='utf-8').splitlines()
    commands = [(['node'] if name.endswith('.mjs') else [sys.executable,'-B','-X','utf8']) +
                [str(test/name)] for name in suites]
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
