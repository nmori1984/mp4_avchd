#!/bin/bash
# make test の本体。ダミー動画だけを使う (実データ・実機は不要)。
#   0) test_timecodes.py  タイムコード計算の単体テスト
#   1) smoke.sh   20.0 / 25.9 / 30.8 秒の3本を連結して AVCHD 化。AVI削除・失敗時の挙動・タイムコード・multiAVCHD不要を確認
#   2) solfege.sh ド・レ・ミ 20 クリップを AVCHD 化し、solfege_check.py で各チャプタの映像・音・キーフレームの位置を測定
cd "$(dirname "$0")/.." || exit 1
W="${1:-$(mktemp -d)}"
python -c "import numpy" 2>/dev/null || { echo "numpy が必要です (pip install numpy / uv run --with numpy)" >&2; exit 1; }

echo "== unit"; python tests/test_timecodes.py || exit 1
echo "== smoke"; bash tests/smoke.sh "$W/smoke" || exit 1
echo "== solfege"; bash tests/solfege.sh "$W/solfege" || exit 1
python tests/solfege_check.py "$W/solfege/out/AVCHD" "$W/solfege/work/timecode.txt" || exit 1
echo "test OK (作業フォルダ: $W)"
