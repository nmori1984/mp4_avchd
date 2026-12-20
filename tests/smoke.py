"""ダミー mp4 (20.0秒 29.97fps / 25.9秒 23.976fps / 30.8秒 29.97fps。実データの先頭3本を切り出した条件を合成映像で再現) を作り、
convert.py を最初から最後まで実行して確認する (数十秒で終わる)。

    python tests/smoke.py [作業フォルダ(省略時は一時フォルダ)]

環境変数 BASELINE_REF=main のように git の ref を渡すと、その版の build_avchd.py (--audio / --mkv / --tsmuxer を持つ版) の出力と、
同じ output.mp4 でバイト比較する (従来方式で作る。multiAVCHD が必要)。
"""

import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile

from common import HERE, Checker, ffmpeg, read_text, run, same_tree

import timecodes

NOW = "2026-12-20,12:00:00"
CONVERT = os.path.join(HERE, "convert.py")


def make_clip(seconds, out, freq, fps="30000/1001"):  # 720x480 / H.264 + AAC 48kHz ステレオ
    ffmpeg("-f", "lavfi", "-i", f"testsrc=size=720x480:rate={fps}:duration={seconds}",
           "-f", "lavfi", "-i", f"sine=frequency={freq}:sample_rate=48000:duration={seconds}",
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ac", "2", "-shortest", out)


def main(argv):
    w = os.path.abspath(argv[0]) if argv else tempfile.mkdtemp()
    os.makedirs(w, exist_ok=True)
    os.chdir(w)
    for d in ("work", "work2", "in", "out", "out2", "out_legacy", "base"):
        shutil.rmtree(d, ignore_errors=True)
    for d in ("work", "work2", "in/a", "in/b"):
        os.makedirs(d)
    c = Checker()

    make_clip(20.0, "in/a/20s.mp4", 440)
    make_clip(25.9, "in/a/25s.mp4", 660, "24000/1001")
    make_clip(30.8, "in/b/30s.mp4", 880)

    # multiAVCHD が無い状態でも通ることを確認する (MULTIAVCHD_TOOLS を存在しない場所にする)
    env = {"MP4_AVCHD_NOW": NOW, "MULTIAVCHD_TOOLS": "C:\\nonexistent"}
    if run([sys.executable, CONVERT, "-i", "in", "-w", "work", "-o", "out"], env=env, log="run.log", check=False):
        c.ng("convert.py 失敗 (run.log)")
        print(read_text("run.log")[-800:])
        return 1
    c.ok("convert.py 成功")

    c.check(not glob.glob("in/**/*.avi", recursive=True), "AVI を削除した", "AVI が残っている")
    c.check(all(os.path.isfile(p) for p in ("in/a/20s.mp4", "in/a/25s.mp4", "in/b/30s.mp4")), "入力 mp4 は残っている", "入力 mp4 が消えた")

    # タイムコード: 0 / 20.0 / 45.9 秒 (各クリップの長さの合計。±0.1秒。合成映像はフレーム数が実データと少し違う)。
    # 全部 00:00:00 の事故も検出する。
    # 厳密な値は、AVI の実フレーム数で決まる (実データ相当の入力では 00:00:00.000 00:00:20.020 00:00:45.913)
    tcs = read_text("work/timecode.txt").split()
    t = [timecodes.parse(x) / 1000 for x in tcs]
    c.check(len(t) == 3 and t[0] == 0 and 19.9 < t[1] < 20.1 and 45.8 < t[2] < 46.0, f"timecode.txt = {' '.join(tcs)}",
            f"timecode.txt が想定外: {' '.join(tcs)}")

    # 合計 (整数µs) と output.mp4 の映像の長さが 1 フレーム (33367µs) 以内で一致する
    m = re.search(r"タイムコード合計.*差 (\d+)us", read_text("run.log"))
    d = int(m.group(1)) if m else None
    c.check(d is not None and d <= 33367, f"タイムコード合計と output.mp4 の映像の長さの差 {d}us",
            f"タイムコード合計と output.mp4 の長さが合わない (差 {d})")

    for f in ("BDMV/STREAM/00000.MTS", "BDMV/CLIPINF/00000.CPI", "BDMV/PLAYLIST/00000.MPL", "BDMV/INDEX.BDM", "BDMV/MOVIEOBJ.BDM",
              "IISVPL/00000.VPL", "details.txt"):
        if not (os.path.isfile(f"out/AVCHD/{f}") and os.path.getsize(f"out/AVCHD/{f}")):
            c.ng(f"出力が無い: {f}")
    with open("out/AVCHD/BDMV/PLAYLIST/00000.MPL", "rb") as f:
        mpl = f.read()
    c.check(all(("  " + x.split(".")[0]).encode() in mpl for x in tcs), "MPL のチャプタ名 = timecode.txt の秒 (切り捨て)",
            "MPL のチャプタ名が timecode.txt と違う")
    print(read_text("out/AVCHD/details.txt"))

    # 失敗時は AVI を残す (tsMuxeR の場所を壊して build_avchd.py を失敗させる)
    rc = run([sys.executable, CONVERT, "-i", "in", "-w", "work", "-o", "out2"], env={"AVCHD_TSMUXER": "C:\\nonexistent.exe"},
             log="run2.log", check=False)
    avis = glob.glob("in/**/*.avi", recursive=True)
    c.check(rc != 0 and len(avis) == 3, "失敗時は非0で終了し AVI 3 個を残す", f"失敗時の動作が想定外 (rc={rc}, avi={len(avis)})")
    for a in avis:
        os.remove(a)

    ref = os.environ.get("BASELINE_REF")
    if ref:
        baseline(c, ref)
    print(f"作業フォルダ: {w}")
    return 1 if c.failed else 0


def baseline(c, ref):
    """git の ref の build_avchd.py と、今の convert.py が、従来方式で同じ出力を作るか。"""
    b = os.path.join(HERE, "_baseline_build_avchd.py")  # templates/ と同じ場所に一時的に置く
    try:
        src = subprocess.run(["git", "-C", HERE, "show", f"{ref}:build_avchd.py"], capture_output=True, check=True).stdout
        with open(b, "wb") as f:
            f.write(src)
        legacy = ["--audio", "aften", "--mkv", "mkvmerge", "--tsmuxer", "C:/multiAVCHD/tools/tsMuxeR.exe"]
        no_tools = {"MULTIAVCHD_TOOLS": None}  # 従来方式 (multiAVCHD 同梱ツール) で作るので、場所は既定のままにする
        ok = run([sys.executable, b, "work/output.mp4", "work/timecode.txt", "base", "--now", NOW, *legacy], env=no_tools, check=False) == 0
        ok = ok and run([sys.executable, CONVERT, "-i", "in", "-w", "work2", "-o", "out_legacy"],
                        env={"MP4_AVCHD_NOW": NOW, "AVCHD_BUILD_OPTS": " ".join(legacy), **no_tools},
                        log="run_legacy.log", check=False) == 0
        ok = ok and same_tree("base/AVCHD", "out_legacy/AVCHD")
        c.check(ok, f"{ref} の build_avchd.py の出力とバイト一致", f"{ref} の出力と不一致")
    finally:
        if os.path.exists(b):
            os.remove(b)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
