"""make lint の本体。構文チェック + ruff。

uv run で動かす (make lint)。uv を使わない場合は、ruff を入れた Python で実行する。
"""

import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def ruff_command():
    """uv run で動かしていれば、仮想環境の ruff が入っている。"""
    for cmd in ([sys.executable, "-m", "ruff"], ["ruff"]):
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
        print("ruff が見つかりません。make lint (uv run) で実行してください", file=sys.stderr)
        failed = True
    elif subprocess.run([*ruff, "check", "."], check=False).returncode:
        failed = True
    if not failed:
        print("lint OK")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
