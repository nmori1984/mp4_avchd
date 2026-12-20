"""timecodes.py の単体テスト。 python tests/test_timecodes.py (外部ツール不要)"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import timecodes as t  # noqa: E402


def check(name, got, want):
    ok = got == want
    print(f"{'OK  ' if ok else 'NG  '}  {name}" + ("" if ok else f": {got!r} != {want!r}"))
    return ok


def main():
    r = [
        check("長さの読み取り", t.parse_duration_us("20.020000"), 20_020_000),
        check("小数なし", t.parse_duration_us("5"), 5_000_000),
        check("小数 7 桁目は切り捨て", t.parse_duration_us("1.0000009"), 1_000_000),
        check("小数が短い", t.parse_duration_us("1.5"), 1_500_000),
        check("フレーム境界 (20.020s=600 フレーム) は 20.020", t.fmt(t.start_ms(20_020_000)), "00:00:20.020"),
        check("ミリ秒は切り上げ (フレーム 1 = 33.3667ms -> 34ms)", t.start_ms(33_367), 34),
        check("先頭は 0", t.start_ms(0), 0),
        check("チャプタの 1ms 手前", t.keyframe_times([0, 20_020, 3_661_001]), "00:00:00.000,00:00:20.019,01:01:01.000"),
        check("パース", t.parse("01:01:01.001"), 3_661_001),
    ]
    starts, total = t.chapter_starts_ms([20_019_999, 25_926_000, 30_800_000])
    r.append(check("3 本の開始位置と合計", (starts, total), ([0, 20_020, 45_946], 76_745_999)))
    # 長い動画でも、丸めが累積しない (各開始位置は、それ以前の長さの合計だけで決まる)
    starts, _ = t.chapter_starts_ms([33_366_667] * 1000)
    r.append(check("1000 本でも、開始位置のずれは 1 フレーム未満", max(abs(s - i * 33_366.667) for i, s in enumerate(starts)) < 34, True))
    for bad in ("", "abc", "1.2.3", "-1"):
        try:
            t.parse_duration_us(bad)
            r.append(check(f"不正な長さ {bad!r} を拒否", "受理", "拒否"))
        except ValueError:
            r.append(check(f"不正な長さ {bad!r} を拒否", "拒否", "拒否"))
    return 0 if all(r) else 1


if __name__ == "__main__":
    raise SystemExit(main())
