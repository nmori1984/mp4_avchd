"""テスト用の共通関数。"""

import os
import subprocess
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # リポジトリのルート
if HERE not in sys.path:
    sys.path.insert(0, HERE)


def run(cmd, env=None, log=None, cwd=None):
    """コマンドを実行して終了コードを返す。log を指定すると、出力をそのファイルに書く (UTF-8)。

    env の値が None の環境変数は取り除く。
    """
    full_env = dict(os.environ, PYTHONIOENCODING="utf-8", **(env or {}))
    full_env = {k: v for k, v in full_env.items() if v is not None}
    cmd = [str(c) for c in cmd]
    if log:
        with open(log, "wb") as f:
            return subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, env=full_env, cwd=cwd, check=False).returncode
    return subprocess.run(cmd, env=full_env, cwd=cwd, check=False).returncode


def ffmpeg(*args, cwd=None):
    rc = run(["ffmpeg", "-v", "error", "-y", *args], cwd=cwd)
    if rc:
        raise RuntimeError(f"ffmpeg が失敗しました (終了コード {rc}): {' '.join(map(str, args))}")


def read_text(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def tree(root):
    """フォルダ内の全ファイルの {相対パス: バイト列}。"""
    files = {}
    for d, _, names in os.walk(root):
        for n in names:
            p = os.path.join(d, n)
            with open(p, "rb") as f:
                files[os.path.relpath(p, root).replace("\\", "/")] = f.read()
    return files


def same_tree(a, b, ignore=()):
    """2 つのフォルダの全ファイルがバイト単位で一致するか。ignore のパス (相対) は比べない。"""
    ta, tb = tree(a), tree(b)
    for p in ignore:
        ta.pop(p, None)
        tb.pop(p, None)
    return ta == tb
