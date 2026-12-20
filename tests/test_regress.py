"""build_avchd.py の出力を、再生OK済みの出力とバイト比較する回帰テスト (作成日時は --now で固定。メンテナ向け)。

環境変数: T30=30秒版のフォルダ (output.mp4, timecode.txt, t/ref.ac3, sd/ がある場所)
          CHILD=44分版の作業フォルダ (output.mp4, timecode.txt, 03.avchd がある場所)
どちらも、このリポジトリには含まれないデータなので、未指定ならスキップする。make regress で実行する。
"""

import os
import sys

import pytest
from common import HERE, run, same_tree

T30 = os.environ.get("T30")
CHILD = os.environ.get("CHILD")
pytestmark = pytest.mark.skipif(not (T30 and CHILD), reason="環境変数 T30 と CHILD にデータの場所を指定すると実行します")

# 再生OK済みの出力は従来方式 (aften / mkvmerge / multiAVCHD 同梱の tsMuxeR 1.10.6) で作ったものなので、その構成を明示する
TOOLS = os.environ.get("MULTIAVCHD_TOOLS", "C:\\multiAVCHD\\tools")
LEGACY = ["--audio", "aften", "--mkv", "mkvmerge", "--tsmuxer", os.path.join(TOOLS, "tsMuxeR.exe")]


@pytest.fixture(scope="module")
def build(tmp_path_factory):
    out = str(tmp_path_factory.mktemp("regress"))

    def _build(src, name, now, *extra):
        cmd = [sys.executable, os.path.join(HERE, "build_avchd.py"), f"{src}/output.mp4", f"{src}/timecode.txt", f"{out}/{name}",
               "--now", now, *extra, *LEGACY]
        assert run(cmd, log=os.devnull) == 0, f"build_avchd.py が失敗: {name}"
        return f"{out}/{name}/AVCHD"

    return _build


def test_30s_matches_multiavchd_and_rebuild_with_reference_audio(build):
    new = build(T30, "B", "2026-12-19,12:09:33", "--ac3", f"{T30}/t/ref.ac3")
    assert same_tree(new, f"{T30}/sd/A_ref1_control/AVCHD"), "A_ref1_control (multiAVCHD 製)"
    assert same_tree(new, f"{T30}/sd/B_rebuild_refaudio/AVCHD"), "B_rebuild_refaudio"


def test_30s_rebuild_with_own_audio(build):
    assert same_tree(build(T30, "C", "2026-12-19,12:26:45"), f"{T30}/sd/C_rebuild_own/AVCHD")


def test_44min_matches_played_output(build):
    assert same_tree(build(CHILD, "E", "2026-12-20,10:46:01"), f"{CHILD}/03.avchd/AVCHD")


def test_44min_matches_except_mts(build):
    """D_full_44min は MTS 以外が一致する。MTS は作成後に output.mp4 が再生成されたため入力が違い、再現できない。"""
    new = build(CHILD, "D", "2026-12-19,12:26:46")
    assert same_tree(new, f"{T30}/sd/D_full_44min/AVCHD", ignore=["BDMV/STREAM/00000.MTS"])
