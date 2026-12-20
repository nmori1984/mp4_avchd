#!/bin/bash
# tsMuxeR 2.7.0 (公式ビルド, Apache-2.0) を tools/ に取得する。multiAVCHD は不要。
#   bash setup_tools.sh
# 取得元: https://github.com/justdan96/tsMuxer/releases/tag/2.7.0 (リポジトリは2025-04にアーカイブ済み)
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
VER=2.7.0
ZIP="tsMuxer-$VER-win64.zip"
URL="https://github.com/justdan96/tsMuxer/releases/download/$VER/$ZIP"
SHA256=e3cf117d2c6f01332188123641c63fe38ab9731ae7aa23645f6f9a261a7a301c
mkdir -p "$HERE/tools"; cd "$HERE/tools"
if [ -f tsMuxeR.exe ] && [ -f tsMuxeR.version ] && [ "$(cat tsMuxeR.version)" = "$VER $SHA256" ]; then echo "取得済み: tools/tsMuxeR.exe ($VER)"; exit 0; fi
tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
curl -fL --retry 3 -o "$tmp/$ZIP" "$URL"
echo "$SHA256 *$tmp/$ZIP" | sha256sum -c - || { echo "SHA256 が一致しません。中止します" >&2; exit 1; }
unzip -o -q "$tmp/$ZIP" tsMuxeR.exe -d .
echo "$VER $SHA256" > tsMuxeR.version
echo "tools/tsMuxeR.exe ($VER) を配置しました"
