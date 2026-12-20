#!/bin/bash
# make_timecodes.sh: ffmpeg用concatファイルリストから各ファイルの開始タイムコード(HH:MM:SS.mmm)を計算して出力する。
#
# 誤差を溜めないための方針:
#  - 各ファイルの長さは ffprobe の文字列(小数6桁)を整数のマイクロ秒として読み、整数のまま足す(浮動小数点を使わない)
#  - 開始位置は ffmpeg の concat と同じく「それ以前の長さの合計」。出力動画は fps=30000/1001 に揃えるので、
#    ffmpeg の fps フィルタと同じく最も近いフレーム位置に丸める
#  - ミリ秒表記にするときは切り上げる (切り捨てるとフレーム境界の手前=前のクリップ側にチャプタが置かれるため)。
#    丸めは各チャプタで1回だけで、合計には持ち越さない (後ろのチャプタほどずれることはない)
#  - 最後に「total_us=合計マイクロ秒」を標準出力に出す (convert.sh が output.mp4 の長さと突き合わせる)
# bc / awk は使わない (bash の整数演算のみ)。

if [ $# -ne 2 ]; then
  echo "Usage: $0 input_file_list output_timecodes"
  echo "  input_file_list  : ffmpeg concat用ファイルリスト"
  echo "  output_timecodes : 出力するタイムコードファイル名"
  exit 1
fi

file_list="$1"
output="$2"
offset_us=0

: > "$output"

while IFS= read -r line
do
  file=${line#"file '"}; file=${file%"'"}

  # このファイルの開始位置: 30000/1001 fps のフレーム格子 (最も近いフレーム) -> ミリ秒 (切り上げ)
  frame=$(( (offset_us * 30000 + 500500000) / 1001000000 ))
  ms=$(( (frame * 1001 + 29) / 30 ))
  printf '%02d:%02d:%02d.%03d\n' $((ms / 3600000)) $((ms / 60000 % 60)) $((ms / 1000 % 60)) $((ms % 1000)) >> "$output"

  duration=$(ffprobe -v error -select_streams v:0 -show_entries format=duration \
            -of default=noprint_wrappers=1:nokey=1 "$file")
  case "$duration" in
    ''|*[!0-9.]*|*.*.*) echo "ffprobe failed: $file (duration='$duration')" >&2; exit 1 ;;
  esac
  int=${duration%%.*}; frac=${duration#*.}
  if [ "$frac" = "$duration" ]; then frac=0; fi
  frac=$(printf '%s000000' "$frac"); frac=${frac:0:6}
  offset_us=$(( offset_us + 10#${int:-0} * 1000000 + 10#$frac ))

done < "$file_list"

echo "Timecodes saved to $output"
echo "total_us=$offset_us"
