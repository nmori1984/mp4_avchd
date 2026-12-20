"""ド・レ・ミ 20 クリップ (約 1 分) を AVCHD 化し、各チャプタの映像・音・キーフレームの位置を測る (numpy が必要)。"""

import os

import pytest
import solfege
import solfege_check


@pytest.fixture(scope="module")
def solfege_dir(tmp_path_factory):
    return solfege.build(tmp_path_factory.mktemp("solfege"))


def test_chapters_land_on_keyframes_and_av_in_sync(solfege_dir, capsys):
    """すべてのチャプタ位置にキーフレームがあり、映像・音の頭がチャプタに合い、後ろほどずれることはない。"""
    rc = solfege_check.main(os.path.join(solfege_dir, "out", "AVCHD"), os.path.join(solfege_dir, "work", "timecode.txt"))
    out = capsys.readouterr().out
    assert rc == 0, out
