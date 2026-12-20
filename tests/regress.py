"""build_avchd.py の出力を、再生OK済みの出力とバイト比較する回帰テスト (作成日時は --now で固定。メンテナ向け)。

    python tests/regress.py [出力先(省略時は一時フォルダ)]

環境変数: T30=30秒版のフォルダ (output.mp4, timecode.txt, t/ref.ac3, sd/ がある場所)
          CHILD=44分版の作業フォルダ (output.mp4, timecode.txt, 03.avchd がある場所)
どちらも、このリポジトリには含まれないデータです。
"""

import os
import sys
import tempfile

from common import HERE, Checker, run, same_tree

# 再生OK済みの出力は従来方式 (aften / mkvmerge / multiAVCHD 同梱の tsMuxeR 1.10.6) で作ったものなので、その構成を明示する
TOOLS = os.environ.get("MULTIAVCHD_TOOLS", "C:\\multiAVCHD\\tools")
LEGACY = ["--audio", "aften", "--mkv", "mkvmerge", "--tsmuxer", os.path.join(TOOLS, "tsMuxeR.exe")]


def main(argv):
    for name, what in (("T30", "30 秒版のフォルダ"), ("CHILD", "44 分版の作業フォルダ")):
        if not os.environ.get(name):
            raise SystemExit(f"環境変数 {name} に{what}を指定してください")
    t30, child = os.environ["T30"], os.environ["CHILD"]
    out = argv[0] if argv else tempfile.mkdtemp()
    c = Checker()

    def build(src, dest, now, *extra):
        cmd = [sys.executable, os.path.join(HERE, "build_avchd.py"), f"{src}/output.mp4", f"{src}/timecode.txt", f"{out}/{dest}",
               "--now", now, *extra, *LEGACY]
        if run(cmd, log=os.devnull, check=False):
            c.ng(f"build failed: {dest}")

    build(t30, "B", "2026-12-19,12:09:33", "--ac3", f"{t30}/t/ref.ac3")
    c.check(same_tree(f"{out}/B/AVCHD", f"{t30}/sd/A_ref1_control/AVCHD"), "A_ref1_control (multiAVCHD製)")
    c.check(same_tree(f"{out}/B/AVCHD", f"{t30}/sd/B_rebuild_refaudio/AVCHD"), "B_rebuild_refaudio")
    build(t30, "C", "2026-12-19,12:26:45")
    c.check(same_tree(f"{out}/C/AVCHD", f"{t30}/sd/C_rebuild_own/AVCHD"), "C_rebuild_own")
    build(child, "E", "2026-12-20,10:46:01")
    c.check(same_tree(f"{out}/E/AVCHD", f"{child}/03.avchd/AVCHD"), "20261219.child/03.avchd")
    # D_full_44min は MTS 以外が一致する。MTS は作成後に output.mp4 が再生成されたため入力が違い、再現できない
    build(child, "D", "2026-12-19,12:26:46")
    c.check(same_tree(f"{out}/D/AVCHD", f"{t30}/sd/D_full_44min/AVCHD", ignore=["BDMV/STREAM/00000.MTS"]), "D_full_44min (MTS以外)")
    return 1 if c.failed else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
