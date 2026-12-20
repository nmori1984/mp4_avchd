"""make test の本体。ダミー動画だけを使う (実データ・実機は不要)。

    python tests/run_tests.py [作業フォルダ(省略時は一時フォルダ)]

  1) test_timecodes.py  タイムコード計算の単体テスト
  2) smoke.py   20.0 / 25.9 / 30.8 秒の3本を連結して AVCHD 化。AVI削除・失敗時の挙動・タイムコード・multiAVCHD不要を確認
  3) solfege.py ド・レ・ミ 20 クリップを AVCHD 化し、solfege_check.py で各チャプタの映像・音・キーフレームの位置を測定
"""

import importlib.util
import os
import sys
import tempfile

import common  # noqa: F401  (リポジトリのルートを sys.path に入れる)
import smoke
import solfege
import solfege_check
import test_timecodes


def main(argv):
    if importlib.util.find_spec("numpy") is None:
        raise SystemExit("numpy が必要です (pip install numpy / uv run --with numpy)")
    w = os.path.abspath(argv[0]) if argv else tempfile.mkdtemp()
    for name, step in (("unit", test_timecodes.main), ("smoke", lambda: smoke.main([f"{w}/smoke"]))):
        print(f"== {name}")
        if step():
            return 1
    print("== solfege")
    solfege.build(f"{w}/solfege")
    if solfege_check.main(f"{w}/solfege/out/AVCHD", f"{w}/solfege/work/timecode.txt"):
        return 1
    print(f"test OK (作業フォルダ: {w})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
