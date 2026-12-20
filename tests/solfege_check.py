"""solfege.sh の出力 (MTS) をデコードし、各クリップの先頭の時刻を測って、timecode.txt のチャプタ時刻と比べる。

    python tests/solfege_check.py <AVCHD フォルダ> <timecode.txt>

先頭 = 映像は赤フレーム (ド)、音は 262Hz の立ち上がり。チャプタ時刻は再生開始 (最初の映像フレーム) を 0 とした時刻。
合格条件:
 - すべてのチャプタ位置にキーフレームがある (カーナビはチャプタの直前のキーフレームから再生するため)
 - 映像の頭がチャプタの直後 (0〜1フレーム未満)
 - 音の頭がチャプタの ±40ms 以内
 - 映像・音とも、後ろのチャプタほどずれが増えない
"""
import os
import subprocess
import sys

import numpy as np

FRAME = 1001 / 30000
SAMPLE_RATE = 48000
WINDOW = 240  # 5ms
KEY_TOLERANCE = 0.0167


def read_chapters(path):
    chapters = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                h, m, s = line.strip().split(":")
                chapters.append(int(h) * 3600 + int(m) * 60 + float(s))
    return chapters


def probe(mts, entries):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", entries, "-of", "csv=p=0", mts],
                         capture_output=True, check=True, text=True)
    return out.stdout.split()


def decode(mts, args):
    return subprocess.run(["ffmpeg", "-v", "error", "-i", mts, *args], capture_output=True, check=True).stdout


def video_starts(mts):
    """(キーフレームの時刻, 赤フレームの開始時刻) を、最初の映像フレームを 0 として返す。"""
    pts = sorted(float(x) for x in " ".join(probe(mts, "frame=pts_time")).replace(",", " ").split())
    t0 = pts[0]
    keys = [float(ln.split(",")[1]) - t0 for ln in probe(mts, "frame=key_frame,pts_time") if ln.startswith("1,")]
    raw = decode(mts, ["-map", "0:v:0", "-vf", "scale=4:4,format=rgb24", "-f", "rawvideo", "-"])
    rgb = np.frombuffer(raw, np.uint8).reshape(-1, 16, 3).mean(1)
    assert len(rgb) == len(pts), (len(rgb), len(pts))
    red = (rgb[:, 0] > 150) & (rgb[:, 1] < 100) & (rgb[:, 2] < 100)
    starts = [pts[i] - t0 for i in range(len(red)) if red[i] and (i == 0 or not red[i - 1])]
    return t0, keys, starts


def audio_starts(mts, t0):
    """ド (262Hz) の立ち上がり時刻を、最初の映像フレームを 0 として返す。"""
    pcm = np.frombuffer(decode(mts, ["-map", "0:a:0", "-ac", "1", "-ar", str(SAMPLE_RATE), "-f", "s16le", "-"]), np.int16)
    n = len(pcm) // WINDOW
    frames = pcm[: n * WINDOW].astype(float).reshape(n, WINDOW) * np.hanning(WINDOW)
    spec = np.abs(np.fft.rfft(frames, 4800, axis=1))  # 10Hz 刻み

    def band(freq):
        return spec[:, int(freq / 10) - 1:int(freq / 10) + 2].max(1)

    energy = np.stack([band(262), band(294), band(330)], 1)
    dominant = np.where(energy.max(1) > 0.05 * energy.max(), energy.argmax(1), -1)
    probe_cmd = ["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=start_time", "-of", "csv=p=0", mts]
    start = subprocess.run(probe_cmd, capture_output=True, check=True, text=True).stdout.split()[0]
    offset = float(start) - t0
    # 直前 200ms に ド が無く、ド になった窓 = ド の立ち上がり
    starts = [i * WINDOW / SAMPLE_RATE + offset for i in range(1, n) if dominant[i] == 0 and not (dominant[max(0, i - 40):i] == 0).any()]
    if dominant[0] == 0:
        starts.insert(0, offset)
    return offset, [t for t in starts if t > -0.5]


def main(avchd, tcfile):
    mts = os.path.join(avchd, "BDMV", "STREAM", "00000.MTS")
    chapters = read_chapters(tcfile)
    t0, keys, v_on = video_starts(mts)
    a_off, a_on = audio_starts(mts, t0)
    print(f"音声の開始 - 映像の開始 = {a_off * 1000:+.1f} ms / 検出: 映像の頭 {len(v_on)}, 音の頭 {len(a_on)} / チャプタ {len(chapters)}")
    if not len(v_on) == len(chapters) == len(a_on):
        print("NG: 検出数が一致しません")
        return 1
    print(" #  チャプタ       映像の頭-チャプタ  音の頭-チャプタ  音-映像")
    for k, (c, v, a) in enumerate(zip(chapters, v_on, a_on, strict=True), 1):
        print(f"{k:2d}  {c:10.3f}  {(v - c) * 1000:+14.1f} ms  {(a - c) * 1000:+12.1f} ms  {(a - v) * 1000:+6.1f} ms")
    v_diff = [v - c for c, v in zip(chapters, v_on, strict=True)]
    a_diff = [a - c for c, a in zip(chapters, a_on, strict=True)]
    v_slope = (v_diff[-1] - v_diff[0]) / (chapters[-1] - chapters[0]) * 1000  # ms/秒
    a_slope = np.polyfit(chapters, a_diff, 1)[0] * 1000
    no_key = [c for c in chapters if not any(abs(k - c) <= KEY_TOLERANCE for k in keys)]
    print(f"キーフレーム {len(keys)} 個 / チャプタ位置にキーフレームが無い: {len(no_key)} 個 {[f'{c:.3f}' for c in no_key][:6]}")
    print(f"映像の頭-チャプタ: 最小 {min(v_diff) * 1000:+.1f} / 最大 {max(v_diff) * 1000:+.1f} ms (1フレーム={FRAME * 1000:.1f} ms)、"
          f"先頭→末尾の増加率 {v_slope:+.4f} ms/秒")
    print(f"音の頭-チャプタ:   最小 {min(a_diff) * 1000:+.1f} / 最大 {max(a_diff) * 1000:+.1f} ms (AAC/AC3 の1フレームは 21〜32ms)、"
          f"傾き {a_slope:+.4f} ms/秒")
    checks = [
        (not no_key, "すべてのチャプタ位置にキーフレームがある (カーナビはその直前のキーフレームから再生する)"),
        (all(-0.0015 <= x < FRAME for x in v_diff) and abs(v_slope) < 0.01, "映像の頭はチャプタの直前〜1フレーム以内で、累積するずれなし"),
        (all(abs(x) <= 0.040 for x in a_diff) and abs(a_slope) < 0.05, "音の頭はチャプタの ±40ms 以内で、累積するずれなし"),
    ]
    for ok, text in checks:
        print(("OK" if ok else "NG") + ": " + text)
    return 0 if all(ok for ok, _ in checks) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
