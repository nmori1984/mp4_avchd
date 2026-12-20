"""make lint の本体。構文チェック + ruff。

ruff が PATH に無ければ `python -m ruff`、次に uvx を試す。どちらも無い場合: uv tool install ruff (または pip install ruff)
"""

import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def ruff_command():
    candidates = [
        ["ruff"] if shutil.which("ruff") else None,
        [sys.executable, "-m", "ruff"],
        ["uvx", "ruff"] if shutil.which("uvx") else None,
    ]
    for cmd in filter(None, candidates):
        if subprocess.run([*cmd, "--version"], capture_output=True, check=False).returncode == 0:
            return cmd
    return None


def main():
    os.chdir(ROOT)
    failed = False
    for d in (".", "tests"):
        for n in sorted(os.listdir(d)):
            if n.endswith(".py"):
                path = os.path.join(d, n)
                try:
                    with open(path, encoding="utf-8") as f:
                        compile(f.read(), path, "exec")
                except SyntaxError as e:
                    print(f"{path}: {e}", file=sys.stderr)
                    failed = True
    ruff = ruff_command()
    if ruff is None:
        print("ruff が見つかりません (uv tool install ruff / pip install ruff)", file=sys.stderr)
        failed = True
    elif subprocess.run([*ruff, "check", "."], check=False).returncode:
        failed = True
    if not failed:
        print("lint OK")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
