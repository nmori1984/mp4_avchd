#!/usr/bin/env python3
"""mp4 を連結して、チャプタ付きの AVCHD を作る。

  python convert.py [-i 入力フォルダ] [-w 作業フォルダ] [-o 出力フォルダ] [作業フォルダ]

  -i / 環境変数 MP4_AVCHD_INPUT    mp4 のあるフォルダ。<入力>/*/*.mp4、無ければ <入力>/*.mp4 (既定: <作業>/00.orig)
  -w / 環境変数 MP4_AVCHD_WORKDIR  作業フォルダ。output.mp4 / avi.txt / timecode.txt をここに作る (既定: カレントフォルダ)
  -o / 環境変数 MP4_AVCHD_OUTPUT   出力フォルダ。<出力>/AVCHD ができる (既定: <作業>/03.avchd)
  環境変数 MP4_AVCHD_NOW=YYYY-MM-DD,HH:MM:SS  作成日時の固定 (回帰テスト用)
  環境変数 AVCHD_BUILD_OPTS  build_avchd.py へ渡す追加オプション (例: "--audio aften --mkv mkvmerge")
  位置引数は -w と同じ。指定の優先順位は 引数 > 環境変数 > 既定。

1) mp4 -> 720x480@29.97 の AVI (rawvideo + PCM)  2) 連結して output.mp4 + timecode.txt
3) build_avchd.py で AVCHD を生成  4) 3 が成功し出力を確認できた場合だけ、手順 1 で作った AVI を削除
   (失敗時は AVI を残すので、同じコマンドで再実行できる)
"""

import argparse
import glob
import os
import subprocess
import sys

import timecodes

HERE = os.path.dirname(os.path.abspath(__file__))
FPS = "30000/1001"
MAX_LENGTH_DIFF_US = 100_000  # 合計の長さと output.mp4 の映像の長さの許容差


def fail(msg):
    print(msg, file=sys.stderr)
    raise SystemExit(1)


def slash(path):
    """ffmpeg / python が Windows 版でも読めるよう、区切りを / にそろえる。"""
    return path.replace("\\", "/")


def absolute(path):
    return slash(os.path.abspath(path))


def run(cmd):
    print("+", " ".join(cmd), flush=True)
    r = subprocess.run(cmd, check=False)
    if r.returncode:
        fail(f"失敗しました (終了コード {r.returncode}): {cmd[0]}。AVI は残します")


def probe(path, entries, *select):
    """ffprobe の値を 1 つ文字列で返す。"""
    cmd = ["ffprobe", "-v", "error", *select, "-show_entries", entries, "-of", "default=noprint_wrappers=1:nokey=1", path]
    r = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if r.returncode:
        fail(f"ffprobe に失敗しました: {path}\n{r.stderr.strip()}")
    return r.stdout.strip()


def parse_args(argv):
    env = os.environ.get
    p = argparse.ArgumentParser(description="mp4 を連結してチャプタ付きの AVCHD を作る", epilog="詳しくは README.md を見てください")
    p.add_argument("-i", dest="input", default=env("MP4_AVCHD_INPUT") or None, help="mp4 のあるフォルダ (既定: <作業>/00.orig)")
    p.add_argument("-w", dest="workdir", default=env("MP4_AVCHD_WORKDIR") or None, help="作業フォルダ (既定: カレントフォルダ)")
    p.add_argument("-o", dest="output", default=env("MP4_AVCHD_OUTPUT") or None,
                   help="出力フォルダ。<出力>/AVCHD ができる (既定: <作業>/03.avchd)")
    p.add_argument("workdir_pos", nargs="?", metavar="作業フォルダ", help="-w と同じ")
    args = p.parse_args(argv)
    if args.workdir_pos:
        args.workdir = args.workdir_pos
    return args


def find_inputs(input_dir):
    mp4s = sorted(glob.glob(glob.escape(input_dir) + "/*/*.mp4")) or sorted(glob.glob(glob.escape(input_dir) + "/*.mp4"))
    if not mp4s:
        fail(f"mp4 が見つかりません: {input_dir}/*/*.mp4 または {input_dir}/*.mp4")
    for mp4 in mp4s:
        if "'" in mp4:
            fail(f"ファイル名に ' を含む mp4 は扱えません: {mp4}")
    return [slash(m) for m in mp4s]


def make_avi(mp4):
    avi = os.path.splitext(mp4)[0] + ".avi"
    run(["ffmpeg", "-y", "-i", mp4, "-vf", f"scale=720:480,fps={FPS}", "-c:v", "rawvideo", "-pix_fmt", "yuv420p",
         "-c:a", "pcm_s16le", "-ar", "48000", "-af", "loudnorm,aresample=async=1,aformat=channel_layouts=stereo", avi])
    return avi


def concat(avis, starts_ms):
    """AVI を連結して output.mp4 を作る。各チャプタの位置にキーフレーム (IDR) を入れる。

    カーナビはチャプタ位置の「直前のキーフレーム」から再生を始めるので、クリップの頭がキーフレームでないと、
    前のクリップの終わり (最大 GOP 長 = 約 8 秒分) から再生される。
    各 AVI の音声は映像より最大 1024 サンプル (約 21ms) 短いので、-af で音声を映像側のタイムスタンプに合わせ、隙間を無音で埋める
    (これが無いと音声だけが前に詰まり、後ろのクリップほど音が映像より早くなる)。
    """
    kf = timecodes.keyframe_times(starts_ms)
    print(f"強制キーフレーム: {kf}")
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "avi.txt", "-fflags", "+genpts", "-fflags", "+igndts",
         "-vf", f"fps={FPS},scale=720:480", "-af", "aresample=async=1:min_hard_comp=0.0001:first_pts=0",
         "-force_key_frames", kf, "-c:v", "libx264", "-r", FPS, "-c:a", "aac", "-ar", "48000", "output.mp4"])


def main(argv=None):
    args = parse_args(sys.argv[1:] if argv is None else argv)

    # 指定された相対パスは、コマンドを実行した場所を基準に絶対パスへ直す (作業フォルダへ移る前に行う)
    input_dir, output_dir = args.input, args.output
    if input_dir:
        if not os.path.isdir(input_dir):
            fail(f"入力フォルダがありません: {input_dir}")
        input_dir = absolute(input_dir)
    if output_dir:
        os.makedirs(output_dir, exist_ok=True)
        output_dir = absolute(output_dir)
    if args.workdir:
        if not os.path.isdir(args.workdir):
            fail(f"作業フォルダがありません: {args.workdir}")
        os.chdir(args.workdir)
    input_dir = input_dir or "00.orig"  # 指定が無ければ、作業フォルダ内の 00.orig (相対パスのまま) と 03.avchd
    output_dir = output_dir or "03.avchd"
    if not os.path.isdir(input_dir):
        fail(f"入力フォルダがありません: {input_dir}")

    mp4s = find_inputs(input_dir)
    avis = [make_avi(mp4) for mp4 in mp4s]

    # 連結リスト (mp4 の並び順をそのまま使う)
    with open("avi.txt", "w", encoding="utf-8", newline="\n") as f:
        f.writelines(f"file '{avi}'\n" for avi in avis)
    print("".join(f"file '{avi}'\n" for avi in avis), end="")

    try:
        durations = [timecodes.parse_duration_us(probe(avi, "format=duration", "-select_streams", "v:0")) for avi in avis]
    except ValueError as e:
        fail(f"ffprobe の結果が不正です: {e}。AVI は残します")
    starts_ms, total_us = timecodes.chapter_starts_ms(durations)
    with open("timecode.txt", "w", encoding="utf-8", newline="\n") as f:
        f.writelines(timecodes.fmt(ms) + "\n" for ms in starts_ms)
    print(f"Timecodes saved to timecode.txt\ntotal_us={total_us}")
    print("".join(timecodes.fmt(ms) + "\n" for ms in starts_ms), end="")
    # タイムコードの確認 (bc が無く全部 00:00:00 になった事故の再発防止)
    if len(starts_ms) != len(avis) or starts_ms[0] != 0 or starts_ms != sorted(set(starts_ms)):
        fail(f"timecode.txt が不正です: {starts_ms}。AVI は残します")

    concat(avis, starts_ms)

    # 合計の長さが output.mp4 の映像の長さと合うか確認する (合わないとチャプタが実際の境界からずれる)
    out_us = int(float(probe("output.mp4", "stream=duration", "-select_streams", "v:0")) * 1_000_000 + 0.5)
    diff_us = abs(out_us - total_us)
    print(f"タイムコード合計 {total_us}us / output.mp4 の映像 {out_us}us (差 {diff_us}us)")
    if diff_us > MAX_LENGTH_DIFF_US:
        fail("output.mp4 の長さとタイムコードの合計が 0.1 秒以上違います。AVI は残します")

    # tsMuxeR を直接実行して AVCHD を作る。チャプタの検証と出力の確認は build_avchd.py が行い、失敗すると非 0 で終わる
    build = [sys.executable, os.path.join(HERE, "build_avchd.py"), "output.mp4", "timecode.txt", output_dir, "--require-keyframes"]
    if os.environ.get("MP4_AVCHD_NOW"):
        build += ["--now", os.environ["MP4_AVCHD_NOW"]]
    build += os.environ.get("AVCHD_BUILD_OPTS", "").split()
    run(build)

    # ここまで成功した場合だけ AVI を削除する (今回の実行で作ったものだけ)
    for avi in avis:
        os.remove(avi)
    print(f"AVI {len(avis)} 個を削除しました")
    print(f"{output_dir}/AVCHD を SDカードのルートにコピーしてください")


if __name__ == "__main__":
    main()
