"""テスト用の共通関数。"""

import os
import subprocess
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # リポジトリのルート
if HERE not in sys.path:
    sys.path.insert(0, HERE)


def run(cmd, env=None, log=None, check=True):
    """コマンドを実行して終了コードを返す。log を指定すると、出力をそのファイルに書く (UTF-8)。"""
    full_env = dict(os.environ, PYTHONIOENCODING="utf-8", **(env or {}))
    full_env = {k: v for k, v in full_env.items() if v is not None}  # 値が None の環境変数は取り除く
    if log:
        with open(log, "wb") as f:
            r = subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, env=full_env, check=False)
    else:
        r = subprocess.run(cmd, env=full_env, check=False)
    if check and r.returncode:
        raise SystemExit(f"失敗しました (終了コード {r.returncode}): {' '.join(map(str, cmd))}")
    return r.returncode


def read_text(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def ffmpeg(*args):
    run(["ffmpeg", "-v", "error", "-y", *args])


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


class Checker:
    """OK / NG を表示して、NG があったかを覚える。"""

    def __init__(self):
        self.failed = False

    def ok(self, msg):
        print(f"OK    {msg}")

    def ng(self, msg):
        print(f"NG    {msg}")
        self.failed = True

    def check(self, cond, ok_msg, ng_msg=None):
        (self.ok if cond else self.ng)(ok_msg if cond or ng_msg is None else ng_msg)
        return cond
