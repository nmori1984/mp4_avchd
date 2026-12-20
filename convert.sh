#!/bin/bash
# 使い方:
#   cd 作業フォルダ && bash /path/to/mp4_avchd/convert.sh          # 従来どおり(作業フォルダの 00.orig/*/*.mp4 を使う)
#   bash /path/to/mp4_avchd/convert.sh [-i 入力フォルダ] [-w 作業フォルダ] [-o 出力フォルダ] [作業フォルダ]
#
#   -i / 環境変数 MP4_AVCHD_INPUT   mp4 のあるフォルダ。<入力>/*/*.mp4、無ければ <入力>/*.mp4 (既定: <作業>/00.orig)
#   -w / 環境変数 MP4_AVCHD_WORKDIR 作業フォルダ。output.mp4 / avi.txt / timecode.txt をここに作る (既定: カレントフォルダ)
#   -o / 環境変数 MP4_AVCHD_OUTPUT  出力フォルダ。<出力>/AVCHD ができる (既定: <作業>/03.avchd)
#   環境変数 MP4_AVCHD_NOW=YYYY-MM-DD,HH:MM:SS  作成日時の固定 (回帰テスト用)
#   環境変数 AVCHD_BUILD_OPTS  build_avchd.py へ渡す追加オプション (例: "--audio aften --mkv mkvmerge")
#   位置引数は -w と同じ。指定の優先順位は 引数 > 環境変数 > 既定。
#
# 1) mp4 -> 720x480@29.97 の AVI(rawvideo+PCM)  2) 連結して output.mp4 + timecode.txt
# 3) build_avchd.py で AVCHD を生成  4) 3 が成功し出力を確認できた場合だけ、手順1で作った AVI を削除
#    (失敗時は AVI を残すので、同じコマンドで再実行できる)
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"

INPUT="${MP4_AVCHD_INPUT:-}"
WORKDIR="${MP4_AVCHD_WORKDIR:-}"
OUTPUT="${MP4_AVCHD_OUTPUT:-}"
while getopts "i:w:o:h" opt; do
  case "$opt" in
    i) INPUT="$OPTARG" ;;
    w) WORKDIR="$OPTARG" ;;
    o) OUTPUT="$OPTARG" ;;
    *) sed -n '2,10p' "$0"; exit 1 ;;
  esac
done
shift $((OPTIND - 1))
if [ $# -gt 1 ]; then echo "引数が多すぎます: $*" >&2; exit 1; fi
if [ $# -eq 1 ]; then WORKDIR="$1"; fi

# 指定された相対パスは、コマンドを実行した場所を基準に絶対パスへ直す(作業フォルダへ移る前に行う)。
# ffmpeg / python は Windows 版なので、cygpath があれば C:/... 形式にする
abs_path() { if command -v cygpath >/dev/null 2>&1; then cygpath -m "$(cd "$1" && pwd)"; else (cd "$1" && pwd); fi; }
if [ -n "$INPUT" ]; then
  [ -d "$INPUT" ] || { echo "入力フォルダがありません: $INPUT" >&2; exit 1; }
  INPUT="$(abs_path "$INPUT")"
fi
if [ -n "$OUTPUT" ]; then
  mkdir -p "$OUTPUT"
  OUTPUT="$(abs_path "$OUTPUT")"
fi
if [ -n "$WORKDIR" ]; then
  [ -d "$WORKDIR" ] || { echo "作業フォルダがありません: $WORKDIR" >&2; exit 1; }
  cd "$WORKDIR"
fi
# 指定が無ければ従来どおり、作業フォルダ内の 00.orig (相対パスのまま) と 03.avchd
INPUT="${INPUT:-00.orig}"
OUTPUT="${OUTPUT:-03.avchd}"
[ -d "$INPUT" ] || { echo "入力フォルダがありません: $INPUT" >&2; exit 1; }

shopt -s nullglob
mp4s=("$INPUT"/*/*.mp4)
[ ${#mp4s[@]} -gt 0 ] || mp4s=("$INPUT"/*.mp4)
[ ${#mp4s[@]} -gt 0 ] || { echo "mp4 が見つかりません: $INPUT/*/*.mp4 または $INPUT/*.mp4" >&2; exit 1; }
for mp4 in "${mp4s[@]}"; do
  case "$mp4" in *"'"*) echo "ファイル名に ' を含む mp4 は扱えません: $mp4" >&2; exit 1 ;; esac
done

avis=()
for mp4 in "${mp4s[@]}"
do
  ffmpeg -y -i "${mp4}" -vf scale=720:480,fps=30000/1001 -c:v rawvideo -pix_fmt yuv420p -c:a pcm_s16le -ar 48000 -af "loudnorm,aresample=async=1,aformat=channel_layouts=stereo"  "${mp4%.*}.avi"
  avis+=("${mp4%.*}.avi")
done

# 連結リスト(ロケールに依存しないよう、mp4 の並び順をそのまま使う)
: > avi.txt
for avi in "${avis[@]}"; do echo "file '$avi'" >> avi.txt; done
cat avi.txt
tc_log="$(bash "$HERE/make_timecodes.sh" avi.txt timecode.txt)"
echo "$tc_log"
cat timecode.txt
# タイムコードの確認 (bc が無く全部 00:00:00 になった事故の再発防止)
n_tc=$(grep -c . timecode.txt)
[ "$n_tc" -eq "${#avis[@]}" ] || { echo "timecode.txt の行数($n_tc)が動画数(${#avis[@]})と違います。AVI は残します" >&2; exit 1; }

# 各チャプタの位置にキーフレーム (IDR) を入れる。カーナビはチャプタ位置の「直前のキーフレーム」から再生を始めるので、
# クリップの頭がキーフレームでないと、前のクリップの終わり (最大 GOP 長 = 約8秒分) から再生される。
# 時刻はチャプタの 1ms 手前 (チャプタは切り上げ、フレームは境界ちょうどなので、境界のフレームが最初の「時刻以降」になる)
kf=$(awk -F'[:.]' '{ ms=(($1*60+$2)*60+$3)*1000+$4-1; if (ms<0) ms=0; printf "%s%02d:%02d:%02d.%03d", (NR>1?",":""), ms/3600000, ms/60000%60, ms/1000%60, ms%1000 }' timecode.txt)
echo "強制キーフレーム: $kf"
# 各 AVI の音声は映像より最大 1024 サンプル(約21ms)短いので、-af で音声を映像側のタイムスタンプに合わせ、隙間を無音で埋める
# (これが無いと音声だけが前に詰まり、後ろのクリップほど音が映像より早くなる)
ffmpeg -y -f concat -safe 0 -i avi.txt -fflags +genpts  -fflags +igndts -vf fps=30000/1001,scale=720:480 -af "aresample=async=1:min_hard_comp=0.0001:first_pts=0" -force_key_frames "$kf" -c:v libx264 -r 30000/1001 -c:a aac -ar 48000  output.mp4


# 合計の長さが output.mp4 の映像の長さと合うか確認する (合わないとチャプタが実際の境界からずれる)
total_us=$(echo "$tc_log" | sed -n 's/^total_us=//p')
out_us=$(ffprobe -v error -select_streams v:0 -show_entries stream=duration -of default=nw=1:nk=1 output.mp4 | awk '{printf "%d", $1*1000000+0.5}')
diff_us=$(( out_us > total_us ? out_us - total_us : total_us - out_us ))
echo "タイムコード合計 ${total_us}us / output.mp4 の映像 ${out_us}us (差 ${diff_us}us)"
[ "$diff_us" -le 100000 ] || { echo "output.mp4 の長さとタイムコードの合計が 0.1 秒以上違います。AVI は残します" >&2; exit 1; }

# multiAVCHDの手動操作の代わり: tsMuxeR直接実行 + multiAVCHD互換の後処理
# (チャプタの検証と出力の確認は build_avchd.py が行い、失敗すると非0で終わる = set -e でここで止まる)
# 回帰テスト用: 環境変数 MP4_AVCHD_NOW=YYYY-MM-DD,HH:MM:SS で作成日時を固定できる
# shellcheck disable=SC2086  # AVCHD_BUILD_OPTS は複数のオプションを空白区切りで渡すので、わざと分割する
python "$HERE/build_avchd.py" output.mp4 timecode.txt "$OUTPUT" --require-keyframes ${MP4_AVCHD_NOW:+--now "$MP4_AVCHD_NOW"} ${AVCHD_BUILD_OPTS:-}

# ここまで成功した場合だけ AVI を削除する (今回の実行で作ったものだけ)
for avi in "${avis[@]}"; do rm -f -- "$avi"; done
echo "AVI ${#avis[@]} 個を削除しました"
echo "$OUTPUT/AVCHD を SDカードのルートにコピーしてください"
