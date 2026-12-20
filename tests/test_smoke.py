"""ダミー mp4 (20.0秒 29.97fps / 25.9秒 23.976fps / 30.8秒 29.97fps。実データの先頭3本を切り出した条件を合成映像で再現) を作り、
convert.py を最初から最後まで実行して確認する (数十秒)。

環境変数 BASELINE_REF=main のように git の ref を渡すと、その版の build_avchd.py (--audio / --mkv / --tsmuxer を持つ版) の出力と、
同じ output.mp4 でバイト比較する (従来方式で作るので、multiAVCHD が必要)。
"""

import glob
import os
import re
import subprocess
import sys

import pytest
from common import HERE, ffmpeg, read_text, run, same_tree

import timecodes

NOW = "2026-12-20,12:00:00"
CONVERT = os.path.join(HERE, "convert.py")
LEGACY = ["--audio", "aften", "--mkv", "mkvmerge", "--tsmuxer", "C:/multiAVCHD/tools/tsMuxeR.exe"]


def make_clip(seconds, out, freq, fps="30000/1001", cwd=None):  # 720x480 / H.264 + AAC 48kHz ステレオ
    ffmpeg("-f", "lavfi", "-i", f"testsrc=size=720x480:rate={fps}:duration={seconds}",
           "-f", "lavfi", "-i", f"sine=frequency={freq}:sample_rate=48000:duration={seconds}",
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ac", "2", "-shortest", out, cwd=cwd)


def avis(w):
    return glob.glob(os.path.join(w, "in", "**", "*.avi"), recursive=True)


@pytest.fixture(scope="module")
def smoke(tmp_path_factory):
    """ダミーの mp4 3 本を作り、convert.py を 1 回実行した作業フォルダ。"""
    w = str(tmp_path_factory.mktemp("smoke"))
    for d in ("work", "work2", "in/a", "in/b"):
        os.makedirs(os.path.join(w, d))
    make_clip(20.0, "in/a/20s.mp4", 440, cwd=w)
    make_clip(25.9, "in/a/25s.mp4", 660, "24000/1001", cwd=w)
    make_clip(30.8, "in/b/30s.mp4", 880, cwd=w)
    # multiAVCHD が無い状態でも通ることを確認する (MULTIAVCHD_TOOLS を存在しない場所にする)
    env = {"MP4_AVCHD_NOW": NOW, "MULTIAVCHD_TOOLS": "C:\\nonexistent"}
    rc = run([sys.executable, CONVERT, "-i", "in", "-w", "work", "-o", "out"], env=env, log=os.path.join(w, "run.log"), cwd=w)
    assert rc == 0, read_text(os.path.join(w, "run.log"))[-1500:]
    return w


def test_avi_deleted_and_inputs_kept(smoke):
    assert avis(smoke) == []
    assert all(os.path.isfile(os.path.join(smoke, p)) for p in ("in/a/20s.mp4", "in/a/25s.mp4", "in/b/30s.mp4"))


def test_timecodes(smoke):
    """0 / 20.0 / 45.9 秒 (各クリップの長さの合計。±0.1秒。合成映像はフレーム数が実データと少し違う)。全部 00:00:00 の事故も検出する。
    厳密な値は AVI の実フレーム数で決まる (実データ相当の入力では 00:00:00.000 00:00:20.020 00:00:45.913)。"""
    t = [timecodes.parse(x) / 1000 for x in read_text(os.path.join(smoke, "work/timecode.txt")).split()]
    assert len(t) == 3
    assert t[0] == 0
    assert 19.9 < t[1] < 20.1
    assert 45.8 < t[2] < 46.0


def test_total_matches_output_length(smoke):
    """合計 (整数µs) と output.mp4 の映像の長さが 1 フレーム (33367µs) 以内で一致する。"""
    m = re.search(r"タイムコード合計.*差 (\d+)us", read_text(os.path.join(smoke, "run.log")))
    assert m, "run.log に長さの突き合わせの行がありません"
    assert int(m.group(1)) <= 33367


def test_output_files(smoke):
    for f in ("BDMV/STREAM/00000.MTS", "BDMV/CLIPINF/00000.CPI", "BDMV/PLAYLIST/00000.MPL", "BDMV/INDEX.BDM", "BDMV/MOVIEOBJ.BDM",
              "IISVPL/00000.VPL", "details.txt"):
        p = os.path.join(smoke, "out", "AVCHD", f)
        assert os.path.isfile(p) and os.path.getsize(p), f"出力が無い: {f}"


def test_mpl_chapter_names(smoke):
    """MPL のチャプタ名 = timecode.txt の秒 (切り捨て)。"""
    with open(os.path.join(smoke, "out/AVCHD/BDMV/PLAYLIST/00000.MPL"), "rb") as f:
        mpl = f.read()
    for tc in read_text(os.path.join(smoke, "work/timecode.txt")).split():
        assert ("  " + tc.split(".")[0]).encode() in mpl, tc


def test_failure_keeps_avis(smoke):
    """tsMuxeR の場所を壊して build_avchd.py を失敗させると、非 0 で終わり AVI を残す。"""
    try:
        rc = run([sys.executable, CONVERT, "-i", "in", "-w", "work", "-o", "out2"], env={"AVCHD_TSMUXER": "C:\\nonexistent.exe"},
                 log=os.path.join(smoke, "run2.log"), cwd=smoke)
        assert rc != 0
        assert len(avis(smoke)) == 3
    finally:
        for a in avis(smoke):
            os.remove(a)


@pytest.mark.skipif(not os.environ.get("BASELINE_REF"), reason="BASELINE_REF が未指定")
@pytest.mark.skipif(not os.path.isfile(LEGACY[-1]), reason="従来方式の tsMuxeR (multiAVCHD) が無い")
def test_same_as_baseline(smoke):
    """git の ref の build_avchd.py と、今の convert.py が、従来方式で同じ出力を作る。"""
    ref = os.environ["BASELINE_REF"]
    b = os.path.join(HERE, "_baseline_build_avchd.py")  # templates/ と同じ場所に一時的に置く
    try:
        src = subprocess.run(["git", "-C", HERE, "show", f"{ref}:build_avchd.py"], capture_output=True, check=True).stdout
        with open(b, "wb") as f:
            f.write(src)
        no_tools = {"MULTIAVCHD_TOOLS": None}  # 従来方式 (multiAVCHD 同梱ツール) で作るので、場所は既定のままにする
        assert run([sys.executable, b, "work/output.mp4", "work/timecode.txt", "base", "--now", NOW, *LEGACY], env=no_tools, cwd=smoke) == 0
        env = {"MP4_AVCHD_NOW": NOW, "AVCHD_BUILD_OPTS": " ".join(LEGACY), **no_tools}
        assert run([sys.executable, CONVERT, "-i", "in", "-w", "work2", "-o", "out_legacy"], env=env,
                   log=os.path.join(smoke, "run_legacy.log"), cwd=smoke) == 0
        assert same_tree(os.path.join(smoke, "base/AVCHD"), os.path.join(smoke, "out_legacy/AVCHD"))
    finally:
        if os.path.exists(b):
            os.remove(b)
