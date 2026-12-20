#!/bin/bash
# ダミー mp4 (20.0秒 29.97fps / 25.9秒 23.976fps / 30.8秒 29.97fps。実データの先頭3本を切り出した条件を合成映像で再現) を作り、convert.py を最初から最後まで実行して確認する (数十秒で終わる)。
#   bash tests/smoke.sh [作業フォルダ(省略時は一時フォルダ)]
# 環境変数 BASELINE_REF=main のように git の ref を渡すと、その版の build_avchd.py (--audio / --mkv / --tsmuxer を持つ版) の出力と、同じ output.mp4 でバイト比較する。
set -u
HERE="$(cd "$(dirname "$0")/.." && pwd)"
W="${1:-$(mktemp -d)}"; mkdir -p "$W"; cd "$W" || exit 1
rm -rf work work2 in out out_legacy base; mkdir -p work work2 in/a in/b
fail=0; ok() { echo "OK    $1"; }; ng() { echo "NG    $1"; fail=1; }

mk() { # 秒数 出力 周波数 fps  (720x480 / H.264 + AAC 48kHz ステレオ)
  ffmpeg -v error -y -f lavfi -i "testsrc=size=720x480:rate=${4:-30000/1001}:duration=$1" \
    -f lavfi -i "sine=frequency=$3:sample_rate=48000:duration=$1" \
    -c:v libx264 -pix_fmt yuv420p -c:a aac -ac 2 -shortest "$2"
}
mk 20.0 in/a/20s.mp4 440; mk 25.9 in/a/25s.mp4 660 24000/1001; mk 30.8 in/b/30s.mp4 880

NOW=2026-12-20,12:00:00
# multiAVCHD が無い状態でも通ることを確認する (MULTIAVCHD_TOOLS を存在しない場所にする)
export PYTHONIOENCODING=utf-8  # ログを grep するため、出力の文字コードを固定する
export MULTIAVCHD_TOOLS='C:\nonexistent'
MP4_AVCHD_NOW=$NOW python "$HERE/convert.py" -i in -w work -o out > run.log 2>&1 && ok "convert.py 成功" || { ng "convert.py 失敗 (run.log)"; tail -5 run.log; exit 1; }

[ -z "$(find in -name '*.avi')" ] && ok "AVI を削除した" || ng "AVI が残っている"
[ -f in/a/20s.mp4 ] && [ -f in/a/25s.mp4 ] && [ -f in/b/30s.mp4 ] && ok "入力 mp4 は残っている" || ng "入力 mp4 が消えた"
# タイムコード: 0 / 20.0 / 45.9 秒 (各クリップの長さの合計。±0.1秒。合成映像はフレーム数が実データと少し違う)。全部 00:00:00 の事故も検出する。
# 厳密な値は、AVI の実フレーム数で決まる (実データ相当の入力では 00:00:00.000 00:00:20.020 00:00:45.913)
tc="$(paste -sd' ' work/timecode.txt)"
echo "$tc" | tr ' ' '\n' | awk -F'[:.]' '{ t[NR]=$1*3600+$2*60+$3+$4/1000 } END { exit !(NR==3 && t[1]==0 && t[2]>19.9 && t[2]<20.1 && t[3]>45.8 && t[3]<46.0) }' \
  && ok "timecode.txt = $tc" || ng "timecode.txt が想定外: $tc"
# 合計(整数µs)と output.mp4 の映像の長さが 1 フレーム (33367µs) 以内で一致する
d=$(grep -a 'タイムコード合計' run.log | sed 's/.*差 \([0-9]*\)us.*/\1/')
[ -n "$d" ] && [ "$d" -le 33367 ] && ok "タイムコード合計と output.mp4 の映像の長さの差 ${d}us" || ng "タイムコード合計と output.mp4 の長さが合わない (差 '${d}')"
for f in BDMV/STREAM/00000.MTS BDMV/CLIPINF/00000.CPI BDMV/PLAYLIST/00000.MPL BDMV/INDEX.BDM BDMV/MOVIEOBJ.BDM IISVPL/00000.VPL details.txt; do
  [ -s "out/AVCHD/$f" ] || ng "出力が無い: $f"; done
labels_ok=1; for t in $(cat work/timecode.txt); do grep -aq "  ${t%.*}" out/AVCHD/BDMV/PLAYLIST/00000.MPL || labels_ok=0; done
[ $labels_ok = 1 ] && ok "MPL のチャプタ名 = timecode.txt の秒 (切り捨て)" || ng "MPL のチャプタ名が timecode.txt と違う"
cat out/AVCHD/details.txt

# 失敗時は AVI を残す (tsMuxeR の場所を壊して build_avchd.py を失敗させる)
rm -rf out2; AVCHD_TSMUXER='C:\nonexistent.exe' python "$HERE/convert.py" -i in -w work -o out2 > run2.log 2>&1
rc=$?; n=$(find in -name '*.avi' | wc -l)
[ $rc -ne 0 ] && [ "$n" -eq 3 ] && ok "失敗時は非0で終了し AVI 3 個を残す" || ng "失敗時の動作が想定外 (rc=$rc, avi=$n)"
find in -name '*.avi' -delete

if [ -n "${BASELINE_REF:-}" ]; then
  B="$HERE/_baseline_build_avchd.py"  # templates/ と同じ場所に一時的に置く
  git -C "$HERE" show "$BASELINE_REF:build_avchd.py" > "$B"
  unset MULTIAVCHD_TOOLS  # 変更前の版は従来方式 (multiAVCHD 同梱ツール) で作る
  LEGACY="--audio aften --mkv mkvmerge --tsmuxer C:/multiAVCHD/tools/tsMuxeR.exe"
  # shellcheck disable=SC2086  # LEGACY は複数のオプション
  python "$B" work/output.mp4 work/timecode.txt base --now $NOW $LEGACY >/dev/null \
    && MP4_AVCHD_NOW=$NOW AVCHD_BUILD_OPTS="$LEGACY" python "$HERE/convert.py" -i in -w work2 -o out_legacy >/dev/null 2>&1 \
    && diff -r base/AVCHD out_legacy/AVCHD >/dev/null && ok "$BASELINE_REF の build_avchd.py の出力とバイト一致" || ng "$BASELINE_REF の出力と不一致"
  rm -f "$B"
fi
echo "作業フォルダ: $W"; exit $fail
