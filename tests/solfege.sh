#!/bin/bash
# ド(1秒)・レ(1秒)・ミ(20秒) の動画を作り、20 本に複製して先頭から切り出し (10.9秒x5, 14.9秒x5, 13.9秒x5, 18.9秒x5)、
# convert.py で AVCHD 化する。どのチャプタ送りでも、頭から ド レ ミ が 1 秒間隔で始まるはず。
# 映像: ド=赤 / レ=緑 / ミ=青 の全面 + 左上にクリップ番号。 音: ド=262Hz / レ=294Hz / ミ=330Hz
#   bash tests/solfege.sh 作業フォルダ [-- convert.py へ渡す追加引数]
set -e
HERE="$(cd "$(dirname "$0")/.." && pwd)"
W="${1:?作業フォルダを指定してください}"; shift || true
mkdir -p "$W"; cd "$W"; rm -rf in work out master.mp4; mkdir -p in/solfege work

FPS=30000/1001
# 22 秒のマスター (映像と音を ド/レ/ミ の区間ごとに作ってつなぐ)
ffmpeg -v error -y \
  -f lavfi -i "color=c=red:s=720x480:r=$FPS:d=1" -f lavfi -i "color=c=green:s=720x480:r=$FPS:d=1" -f lavfi -i "color=c=blue:s=720x480:r=$FPS:d=20" \
  -f lavfi -i "sine=f=262:r=48000:d=1" -f lavfi -i "sine=f=294:r=48000:d=1" -f lavfi -i "sine=f=330:r=48000:d=20" \
  -filter_complex "[0:v][1:v][2:v]concat=n=3:v=1:a=0[v];[3:a][4:a][5:a]concat=n=3:v=0:a=1,volume=4[a]" \
  -map "[v]" -map "[a]" -c:v libx264 -preset veryfast -pix_fmt yuv420p -c:a aac -ac 2 -ar 48000 master.mp4

durs=(10.9 10.9 10.9 10.9 10.9 14.9 14.9 14.9 14.9 14.9 13.9 13.9 13.9 13.9 13.9 18.9 18.9 18.9 18.9 18.9)
for i in $(seq 1 20); do
  n=$(printf '%02d' $i)
  ffmpeg -v error -y -i master.mp4 -t "${durs[$((i-1))]}" \
    -vf "drawtext=fontfile='C\\:/Windows/Fonts/arial.ttf':text='$n':fontsize=120:fontcolor=white:x=30:y=20" \
    -c:v libx264 -preset veryfast -pix_fmt yuv420p -c:a aac -ac 2 -ar 48000 "in/solfege/$n.mp4"
done
MP4_AVCHD_NOW="${MP4_AVCHD_NOW:-2026-12-20,18:00:00}" python "$HERE/convert.py" -i in -w work -o out "$@" > convert.log 2>&1 || { tail -20 convert.log; exit 1; }
echo "作成: $W/out/AVCHD"; cat work/timecode.txt | paste -sd' '
