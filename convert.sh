#!/bin/bash
# 作業フォルダ(00.orig/*/*.mp4 がある場所)で実行する:  bash /path/to/mp4_avchd/convert.sh
# 1) mp4 -> 720x480@29.97 の AVI(rawvideo+PCM)  2) 連結して output.mp4 + timecode.txt
# 3) build_avchd.py で 03.avchd/AVCHD を生成
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"

for mp4 in 00.orig/*/*.mp4
do
  ffmpeg -y -i "${mp4}" -vf scale=720:480,fps=30000/1001 -c:v rawvideo -pix_fmt yuv420p -c:a pcm_s16le -ar 48000 -af "loudnorm,aresample=async=1,aformat=channel_layouts=stereo"  "${mp4%.*}.avi"
done

ls 00.orig/*/*.avi | sed "s/^/file '/g" | sed "s/$/'/g" | tee avi.txt
ffmpeg -y -f concat -safe 0 -i avi.txt -fflags +genpts  -fflags +igndts -vf fps=30000/1001,scale=720:480 -c:v libx264 -r 30000/1001 -c:a aac -ar 48000  output.mp4

bash "$HERE/make_timecodes.sh" avi.txt timecode.txt
cat timecode.txt

# multiAVCHDの手動操作の代わり: tsMuxeR直接実行 + multiAVCHD互換の後処理
python "$HERE/build_avchd.py" output.mp4 timecode.txt 03.avchd
echo "03.avchd/AVCHD を SDカードのルートにコピーしてください"
