#!/bin/bash
# build_avchd.py の出力を、再生OK済みの出力とバイト比較する回帰テスト(作成日時は --now で固定)。
#   bash tests/regress.sh [出力先(省略時は一時フォルダ)]
# 環境変数: T30=30秒版のフォルダ(output.mp4, timecode.txt, t/ref.ac3, sd/ がある場所)
#           CHILD=44分版の作業フォルダ(output.mp4, timecode.txt, 03.avchd がある場所)
# どちらも、このリポジトリには含まれないデータです(メンテナ向け)。
set -u
HERE="$(cd "$(dirname "$0")/.." && pwd)"
T30="${T30:?T30 に 30 秒版のフォルダを指定してください}"
CHILD="${CHILD:?CHILD に 44 分版の作業フォルダを指定してください}"
OUT="${1:-$(mktemp -d)}"
fail=0
cmp_dir() { # 名前 新 基準
  if diff -r "$2" "$3" >/dev/null 2>&1; then echo "OK    $1"; else echo "NG    $1"; fail=1; fi
}
# 再生OK済みの出力は従来方式 (aften / mkvmerge / multiAVCHD 同梱の tsMuxeR 1.10.6) で作ったものなので、その構成を明示する
LEGACY="--audio aften --mkv mkvmerge --tsmuxer ${MULTIAVCHD_TOOLS:-C:\\multiAVCHD\\tools}\\tsMuxeR.exe"
bld() { python "$HERE/build_avchd.py" "$@" $LEGACY >/dev/null || { echo "NG    build failed: $*"; fail=1; }; }

bld "$T30/output.mp4" "$T30/timecode.txt" "$OUT/B" --ac3 "$T30/t/ref.ac3" --now 2026-12-19,12:09:33
cmp_dir "A_ref1_control (multiAVCHD製)"  "$OUT/B/AVCHD" "$T30/sd/A_ref1_control/AVCHD"
cmp_dir "B_rebuild_refaudio"             "$OUT/B/AVCHD" "$T30/sd/B_rebuild_refaudio/AVCHD"
bld "$T30/output.mp4" "$T30/timecode.txt" "$OUT/C" --now 2026-12-19,12:26:45
cmp_dir "C_rebuild_own"                  "$OUT/C/AVCHD" "$T30/sd/C_rebuild_own/AVCHD"
bld "$CHILD/output.mp4" "$CHILD/timecode.txt" "$OUT/E" --now 2026-12-20,10:46:01
cmp_dir "20261219.child/03.avchd"        "$OUT/E/AVCHD" "$CHILD/03.avchd/AVCHD"
# D_full_44min は MTS 以外が一致する。MTS は作成後に output.mp4 が再生成されたため入力が違い、再現できない
bld "$CHILD/output.mp4" "$CHILD/timecode.txt" "$OUT/D" --now 2026-12-19,12:26:46
n=$(diff -rq "$OUT/D/AVCHD" "$T30/sd/D_full_44min/AVCHD" | grep -vc 'STREAM/00000.MTS')
[ "$n" -eq 0 ] && echo "OK    D_full_44min (MTS以外)" || { echo "NG    D_full_44min (MTS以外)"; fail=1; }
exit $fail
