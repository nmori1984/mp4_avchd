#!/usr/bin/env python3
"""mp4 を連結して、チャプタ付きの AVCHD を作る。

  python convert.py [-i 入力フォルダ] [-w 作業フォルダ] [-o 出力フォルダ] [作業フォルダ]

  -i / 環境変数 MP4_AVCHD_INPUT    mp4 のあるフォルダ。<入力>/*/*.mp4、無ければ <入力>/*.mp4 (既定: <作業>/00.orig)
  -w / 環境変数 MP4_AVCHD_WORKDIR  作業フォルダ (無ければ作る)。中間の出力 (output.mp4 など) を置く (既定: カレントフォルダ)
  -o / 環境変数 MP4_AVCHD_OUTPUT   出力フォルダ。<出力>/AVCHD ができる (既定: <作業>/03.avchd)
  環境変数 MP4_AVCHD_NOW=YYYY-MM-DD,HH:MM:SS  作成日時の固定 (回帰テスト用)
  環境変数 AVCHD_BUILD_OPTS  build_avchd.py へ渡す追加オプション (例: "--audio aften --mkv mkvmerge")
  位置引数は -w と同じ。指定の優先順位は 引数 > 環境変数 > 既定。

1) 各 mp4 の長さからフレーム数を求め、timecode.txt を作る
2) ffmpeg の concat フィルタで mp4 から直接つなぎ (720x480@29.97、クリップごとに loudnorm)、1 回のエンコードで output.mp4 を作る
3) build_avchd.py で AVCHD を生成 (中間ファイルは作らない。失敗したら同じコマンドで再実行できる)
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
        fail(f"失敗しました (終了コード {r.returncode}): {cmd[0]}")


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


def clip_frames(mp4):
    """mp4 の映像の長さから、30000/1001 fps に揃えたときのフレーム数を求める (エンコード前に決まる)。"""
    text = probe(mp4, "stream=duration", "-select_streams", "v:0")
    if text == "N/A":
        text = probe(mp4, "format=duration")
    try:
        frames = timecodes.frames_from_us(timecodes.parse_duration_us(text))
    except ValueError as e:
        fail(f"ffprobe の結果が不正です: {mp4}: {e}")
    if frames < 1:
        fail(f"映像が短すぎます: {mp4}")
    return frames


def filter_script(frame_counts):
    """全クリップを 720x480 / 29.97fps / ステレオ 48kHz に揃えて concat するフィルタ。

    - 映像: 各クリップをちょうど N フレームにする (足りなければ最後のコマを複製し、多ければ切る)。
    - 音声: クリップごとに loudnorm し、映像と同じ長さにそろえる (短ければ無音で埋め、長ければ切る)。
      各クリップの音声と映像の長さが同じなので、連結しても音声だけが前に詰まらず、ずれが累積しない
      (concat フィルタもセグメントごとに長さを合わせる)。
    """
    lines = []
    for i, n in enumerate(frame_counts):
        samples = (n * 1001 * 48000 + 15000) // 30000  # N フレームの長さ (48kHz のサンプル数)
        lines.append(f"[{i}:v:0]setpts=PTS-STARTPTS,scale=720:480,setsar=1,fps={FPS},format=yuv420p,"
                     f"tpad=stop=3:stop_mode=clone,trim=end_frame={n},setpts=PTS-STARTPTS[v{i}];")
        lines.append(f"[{i}:a:0]loudnorm,aresample=48000:async=1:first_pts=0,aformat=sample_fmts=fltp:channel_layouts=stereo,"
                     f"asetpts=PTS-STARTPTS,apad,atrim=end_sample={samples},asetpts=PTS-STARTPTS[a{i}];")
    pads = "".join(f"[v{i}][a{i}]" for i in range(len(frame_counts)))
    lines.append(f"{pads}concat=n={len(frame_counts)}:v=1:a=1[v][a];")
    lines.append("[a]asplit=2[a1][a2]")  # a1 -> output.mp4 の AAC、a2 -> AC3 (loudnorm の出力から AC3 へ、非可逆変換は 1 回)
    return "\n".join(lines) + "\n"


def encode(mp4s, frame_counts, starts_ms, direct_ac3=True):
    """mp4 から直接つないで、1 回のエンコードで output.mp4 を作る (中間ファイルなし)。各チャプタの位置にキーフレーム (IDR) を入れる。

    カーナビはチャプタ位置の「直前のキーフレーム」から再生を始めるので、クリップの頭がキーフレームでないと、
    前のクリップの終わり (最大 GOP 長 = 約 8 秒分) から再生される。
    フィルタは長いので、ファイル (filter.txt) に書いて渡す (コマンドラインの長さの上限を避ける)。
    """
    kf = timecodes.keyframe_times(starts_ms)
    print(f"強制キーフレーム: {kf}")
    with open("filter.txt", "w", encoding="utf-8", newline="\n") as f:
        f.write(filter_script(frame_counts))
    cmd = ["ffmpeg", "-y"]
    for mp4 in mp4s:
        cmd += ["-i", mp4]
    cmd += ["-filter_complex_script", "filter.txt", "-map", "[v]", "-map", "[a1]", "-force_key_frames", kf,
            "-c:v", "libx264", "-r", FPS, "-c:a", "aac", "-ar", "48000", "output.mp4"]
    if direct_ac3:
        cmd += ["-map", "[a2]", "-c:a", "ac3", "-b:a", "128k", "-ar", "48000", "-ac", "2", "audio.ac3"]
    else:
        cmd += ["-map", "[a2]", "-f", "null", "-"]
    run(cmd)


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
        os.makedirs(args.workdir, exist_ok=True)
        os.chdir(args.workdir)
    input_dir = input_dir or "00.orig"  # 指定が無ければ、作業フォルダ内の 00.orig (相対パスのまま) と 03.avchd
    output_dir = output_dir or "03.avchd"
    if not os.path.isdir(input_dir):
        fail(f"入力フォルダがありません: {input_dir}")

    mp4s = find_inputs(input_dir)
    frame_counts = [clip_frames(mp4) for mp4 in mp4s]

    # タイムコードは、エンコード前に各クリップのフレーム数から決まる
    starts_ms, total_frames = timecodes.chapter_starts_from_frames(frame_counts)
    total_us = timecodes.frames_to_us(total_frames)
    with open("timecode.txt", "w", encoding="utf-8", newline="\n") as f:
        f.writelines(timecodes.fmt(ms) + "\n" for ms in starts_ms)
    print(f"Timecodes saved to timecode.txt\ntotal_us={total_us}")
    print("".join(f"{timecodes.fmt(ms)}  {mp4}  ({n} frames)\n" for ms, mp4, n in zip(starts_ms, mp4s, frame_counts, strict=True)), end="")
    # タイムコードの確認 (bc が無く全部 00:00:00 になった事故の再発防止)
    if len(starts_ms) != len(mp4s) or starts_ms[0] != 0 or starts_ms != sorted(set(starts_ms)):
        fail(f"timecode.txt が不正です: {starts_ms}")

    # AC3 は、loudnorm した音声から直接作る (build_avchd.py に --ac3 で渡す)。AAC を経由しない。
    # 従来構成 (AVCHD_BUILD_OPTS に --audio を指定) のときは、build_avchd.py が output.mp4 の AAC から作る
    extra = os.environ.get("AVCHD_BUILD_OPTS", "").split()
    direct_ac3 = "--audio" not in extra and "--ac3" not in extra
    encode(mp4s, frame_counts, starts_ms, direct_ac3)

    # 計算した合計の長さが output.mp4 の映像の長さと合うか確認する (合わないとチャプタが実際の境界からずれる)
    out_us = int(float(probe("output.mp4", "stream=duration", "-select_streams", "v:0")) * 1_000_000 + 0.5)
    diff_us = abs(out_us - total_us)
    print(f"タイムコード合計 {total_us}us / output.mp4 の映像 {out_us}us (差 {diff_us}us)")
    if diff_us > MAX_LENGTH_DIFF_US:
        fail("output.mp4 の長さとタイムコードの合計が 0.1 秒以上違います")

    # tsMuxeR を直接実行して AVCHD を作る。チャプタの検証と出力の確認は build_avchd.py が行い、失敗すると非 0 で終わる
    build = [sys.executable, os.path.join(HERE, "build_avchd.py"), "output.mp4", "timecode.txt", output_dir, "--require-keyframes"]
    if os.environ.get("MP4_AVCHD_NOW"):
        build += ["--now", os.environ["MP4_AVCHD_NOW"]]
    if direct_ac3:
        build += ["--ac3", "audio.ac3"]
    build += extra
    run(build)

    print(f"{output_dir}/AVCHD を SDカードのルートにコピーしてください")


if __name__ == "__main__":
    main()
