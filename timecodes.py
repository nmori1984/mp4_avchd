"""チャプタのタイムコード計算 (convert.py が使う)。

誤差を溜めないための方針:
 - 各ファイルの長さは ffprobe の文字列 (小数6桁) を整数のマイクロ秒として読み、整数のまま足す (浮動小数点を使わない)
 - 開始位置は ffmpeg の concat と同じく「それ以前の長さの合計」。出力動画は 30000/1001 fps に揃えるので、
   ffmpeg の fps フィルタと同じく最も近いフレーム位置に丸める
 - ミリ秒表記にするときは切り上げる (切り捨てるとフレーム境界の手前 = 前のクリップ側にチャプタが置かれるため)。
   丸めは各チャプタで 1 回だけで、合計には持ち越さない (後ろのチャプタほどずれることはない)
"""

import re

_DURATION = re.compile(r"\d+(\.\d+)?")


def parse_duration_us(text):
    """ffprobe の長さの文字列 ("20.020000" など) を整数のマイクロ秒にする。小数 7 桁目以降は切り捨て。"""
    text = text.strip()
    if not _DURATION.fullmatch(text):
        raise ValueError(f"長さを読めません: {text!r}")
    whole, _, frac = text.partition(".")
    return int(whole) * 1_000_000 + int((frac + "000000")[:6])


def start_ms(offset_us):
    """開始位置 (マイクロ秒) を 30000/1001 fps の最も近いフレーム位置に丸め、ミリ秒 (切り上げ) にする。"""
    frame = (offset_us * 30000 + 500_500_000) // 1_001_000_000
    return (frame * 1001 + 29) // 30


def chapter_starts_ms(durations_us):
    """各ファイルの長さ (µs) から、各ファイルの開始位置 (ms) の一覧と、長さの合計 (µs) を返す。"""
    starts, offset = [], 0
    for d in durations_us:
        starts.append(start_ms(offset))
        offset += d
    return starts, offset


def fmt(ms):
    return f"{ms // 3_600_000:02d}:{ms // 60_000 % 60:02d}:{ms // 1000 % 60:02d}.{ms % 1000:03d}"


def parse(text):
    """HH:MM:SS.mmm をミリ秒にする。"""
    m = re.fullmatch(r"(\d+):(\d+):(\d+)\.(\d{3})", text.strip())
    if not m:
        raise ValueError(f"タイムコードを読めません: {text!r}")
    h, mi, s, ms = map(int, m.groups())
    return ((h * 60 + mi) * 60 + s) * 1000 + ms


def keyframe_times(starts_ms):
    """強制キーフレームの時刻。チャプタの 1ms 手前 (チャプタは切り上げ、フレームは境界ちょうどなので、
    境界のフレームが最初の「時刻以降」のフレームになる)。"""
    return ",".join(fmt(max(ms - 1, 0)) for ms in starts_ms)
