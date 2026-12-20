"""timecodes.py の単体テスト (外部ツール不要)。"""

import pytest

import timecodes as t


@pytest.mark.parametrize(
    ("text", "us"),
    [("20.020000", 20_020_000), ("5", 5_000_000), ("1.0000009", 1_000_000), ("1.5", 1_500_000)],
)
def test_parse_duration(text, us):
    assert t.parse_duration_us(text) == us


@pytest.mark.parametrize("bad", ["", "abc", "1.2.3", "-1"])
def test_parse_duration_rejects_bad_input(bad):
    with pytest.raises(ValueError):
        t.parse_duration_us(bad)


def test_frame_boundary_is_kept():
    assert t.fmt(t.start_ms(20_020_000)) == "00:00:20.020"  # 20.020s = 600 フレーム


def test_milliseconds_round_up():
    assert t.start_ms(33_367) == 34  # フレーム 1 = 33.3667ms -> 34ms
    assert t.start_ms(0) == 0


def test_keyframe_one_millisecond_before_chapter():
    assert t.keyframe_times([0, 20_020, 3_661_001]) == "00:00:00.000,00:00:20.019,01:01:01.000"


def test_parse_timecode():
    assert t.parse("01:01:01.001") == 3_661_001


def test_start_positions_and_total():
    starts, total = t.chapter_starts_ms([20_019_999, 25_926_000, 30_800_000])
    assert (starts, total) == ([0, 20_020, 45_946], 76_745_999)


def test_rounding_does_not_accumulate():
    starts, _ = t.chapter_starts_ms([33_366_667] * 1000)
    assert max(abs(s - i * 33_366.667) for i, s in enumerate(starts)) < 34  # 1 フレーム未満


def test_frames_and_starts_from_frames():
    assert t.frames_from_us(20_000_000) == 599  # 599.4 -> 599 (四捨五入。ffmpeg の fps フィルタの出力フレーム数と同じ)
    starts, total = t.chapter_starts_from_frames([600, 776, 923])
    assert (starts, total) == ([0, 20_020, 45_913], 2299)
    assert t.frames_to_us(600) == 20_020_000
