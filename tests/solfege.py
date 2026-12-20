"""ド(1秒)・レ(1秒)・ミ(20秒) の動画を作り、20 本に複製して先頭から切り出し (10.9秒x5, 14.9秒x5, 13.9秒x5, 18.9秒x5)、
convert.py で AVCHD 化する。どのチャプタ送りでも、頭から ド レ ミ が 1 秒間隔で始まるはず。
映像: ド=赤 / レ=緑 / ミ=青 の全面 + 左上にクリップ番号。 音: ド=262Hz / レ=294Hz / ミ=330Hz

    python tests/solfege.py 作業フォルダ

出力: 作業フォルダ/out/AVCHD と 作業フォルダ/work/timecode.txt (約 1 分)
"""

import os
import shutil
import sys

from common import HERE, ffmpeg, read_text, run

FPS = "30000/1001"
DURATIONS = [10.9] * 5 + [14.9] * 5 + [13.9] * 5 + [18.9] * 5
FONT = "C\\:/Windows/Fonts/arial.ttf"  # ffmpeg のフィルタ内の書き方 (C\:/...)


def build(w, now="2026-12-20,18:00:00"):
    """作業フォルダ w に、ド・レ・ミ 20 クリップの AVCHD (w/out/AVCHD) と w/work/timecode.txt を作る。"""
    w = os.path.abspath(w)
    os.makedirs(w, exist_ok=True)
    for d in ("in", "work", "out"):
        shutil.rmtree(os.path.join(w, d), ignore_errors=True)
    os.makedirs(os.path.join(w, "in", "solfege"))
    os.makedirs(os.path.join(w, "work"))

    # 22 秒のマスター (映像と音を ド/レ/ミ の区間ごとに作ってつなぐ)
    inputs = []
    for color, sec in (("red", 1), ("green", 1), ("blue", 20)):
        inputs += ["-f", "lavfi", "-i", f"color=c={color}:s=720x480:r={FPS}:d={sec}"]
    for freq, sec in ((262, 1), (294, 1), (330, 20)):
        inputs += ["-f", "lavfi", "-i", f"sine=f={freq}:r=48000:d={sec}"]
    ffmpeg(*inputs, "-filter_complex", "[0:v][1:v][2:v]concat=n=3:v=1:a=0[v];[3:a][4:a][5:a]concat=n=3:v=0:a=1,volume=4[a]",
           "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-ac", "2", "-ar", "48000", "master.mp4", cwd=w)

    for i, sec in enumerate(DURATIONS, 1):
        n = f"{i:02d}"
        ffmpeg("-i", "master.mp4", "-t", str(sec),
               "-vf", f"drawtext=fontfile='{FONT}':text='{n}':fontsize=120:fontcolor=white:x=30:y=20",
               "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ac", "2", "-ar", "48000",
               f"in/solfege/{n}.mp4", cwd=w)

    log = os.path.join(w, "convert.log")
    rc = run([sys.executable, os.path.join(HERE, "convert.py"), "-i", "in", "-w", "work", "-o", "out"],
             env={"MP4_AVCHD_NOW": os.environ.get("MP4_AVCHD_NOW", now)}, log=log, cwd=w)
    if rc:
        raise RuntimeError("convert.py が失敗しました:\n" + read_text(log)[-2000:])
    return w


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("使い方: python tests/solfege.py 作業フォルダ")
    out = build(sys.argv[1])
    print(f"作成: {out}/out/AVCHD")
    print(" ".join(read_text(os.path.join(out, "work", "timecode.txt")).split()))
