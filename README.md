# mp4_avchd

チャプタ付きの MP4 を、カーナビで再生できる AVCHD フォルダ (`AVCHD/`) に変換するスクリプト集です。
SD カードのルート直下に `AVCHD` フォルダを置くと、カーナビがビデオとして再生します。

これまで [multiAVCHD](http://www.multiavchd.com/) を GUI で手動操作していた最後の工程を、
multiAVCHD の内部処理 (tsMuxeR) を直接呼び出す形で自動化しました。

> **対象は限定的です。** 次の形態の入力だけを想定しており、任意の動画の変換には対応しません。
> - 映像: 720x480 / 29.97fps / H.264 の 1 本の `output.mp4` (複数動画を連結済み)
> - 音声: AAC 48kHz ステレオ
> - チャプタ: `timecode.txt` (1 行 1 チャプタ、`HH:MM:SS.mmm`)
> - 出力: multiAVCHD の「Panasonic Viera TV / Camcorder (SDHC) (NTSC)」モードと同等の 1 タイトル構成

## 使い方

作業フォルダ (`00.orig/<分類>/*.mp4` がある場所) で実行します。

```bash
bash /path/to/mp4_avchd/convert.sh
```

1. 各 mp4 を 720x480@29.97 の AVI (rawvideo + PCM、loudnorm 済み) に変換
2. AVI を連結して `output.mp4` を作成し、各動画の開始時刻を `timecode.txt` に出力
3. `build_avchd.py` で `03.avchd/AVCHD` を生成

`03.avchd/AVCHD` を SD カードのルートにコピーしてください。

`build_avchd.py` だけを単独で使うこともできます。

```bash
python build_avchd.py output.mp4 timecode.txt 出力先 [--ac3 ファイル] [--now YYYY-MM-DD,HH:MM:SS]
```

`--ac3` で AC3 音声を直接指定、`--now` で作成日時を固定できます (回帰テスト用)。

## 必要なもの

- Windows + Git Bash
- Python 3
- ffmpeg / ffprobe (PATH 上)
- [multiAVCHD](http://www.multiavchd.com/) のインストール (`C:\multiAVCHD\tools` の `tsMuxeR.exe` `mkvmerge.exe` `faad.exe` `aften.exe` を利用)
  - 場所が違う場合は環境変数 `MULTIAVCHD_TOOLS` で指定します。
  - multiAVCHD 本体の GUI は使いません。

## 変換の仕組み

multiAVCHD のログと出力ファイルを解析して、次の処理を再現しています。

1. `mkvmerge` で mp4 を mkv に変換 (multiAVCHD と同じ経路)
2. `faad` で AAC を PCM に、`aften` で AC3 (128kbps) に変換
3. `tsMuxeR --blu-ray` で BDMV (`.m2ts` / `.clpi` / `.mpls` / `index.bdmv` / `MovieObject.bdmv`) を作成。チャプタは `--custom-chapters` で渡す
4. AVCHD 向けに後処理 (これが無いとナビで「サポートされているデータがありません」と表示された)
   - 全ファイルのバージョン文字列を `0200` から `0100` に変更
   - `CPI` に 94 バイトの固定拡張データを追加し、ClipInfo の 1 バイトを補正
   - `MPL` に `PLEX` 拡張 (作成日時、タイトル、チャプタ名 `HH:MM:SS`) を追加
   - `INDEX.BDM` と `MOVIEOBJ.BDM` は固定テンプレート (`INDEX.BDM` は日時のみ可変)
   - 8.3 形式のファイル名 (`.MTS` `.CPI` `.MPL` `.BDM`) にして `BACKUP/` にも同じものを置く
   - `IISVPL/00000.VPL` は `MPL` のコピー、`details.txt` を生成
5. `AVCHDTN` (サムネイル DB) と `HDAVCTN` は multiAVCHD 出力から取り出した固定ファイルをコピー

`templates/` の中身は、multiAVCHD が 30 秒・2 チャプタの動画から出力したファイルの一部です。
サムネイルは別の動画のものなので、ナビのメニュー画像は実際の映像と一致しませんが、再生には影響しませんでした。

### multiAVCHD との一致度

同じ入力・同じ AC3 音声・同じ作成日時を与えると、`AVCHD` フォルダ内の全ファイルが multiAVCHD の出力と**バイト単位で一致**します
(`multiAVCHD.log` / `.mpf` を除く)。

唯一再現できていないのは AC3 音声のビット列です。multiAVCHD と同じ `faad` + `aften -b 128` を使っていますが、
符号化結果が一致するオプションは見つかりませんでした (どちらも有効な AC3 128kbps で、再生には影響しませんでした)。

## 動作確認した環境

| 項目 | 内容 |
|---|---|
| OS | Windows 11 Home 10.0.26300 |
| シェル / Python | Git Bash、Python 3.10.10 |
| ffmpeg | 2023-07-19 git-efa6cec759 (gyan.dev full build) |
| multiAVCHD | v4.1 (build 771)。同梱 tsMuxeR 1.10.6、aften (SVN)、faad 2.7 |
| 出力モード (multiAVCHD) | Panasonic Viera TV / Camcorder (SDHC) (NTSC) |
| カーナビ | Panasonic CN-R300D |

### 再生確認の結果 (2026-12)

CN-R300D に SD カードで入れて、次のすべてが再生できました。

| 内容 | 結果 |
|---|---|
| multiAVCHD 製 (30 秒 / 2 チャプタ) | 再生OK |
| 本ツールで再構築 (音声は multiAVCHD と同じ AC3) | 再生OK |
| 本ツールで再構築 (音声は faad + aften で生成) | 再生OK |
| 本ツールで作成 (約 44 分 / 14 チャプタ) | 再生OK |
| `convert.sh` 一式で mp4 から作成 (約 44 分 / 14 チャプタ、2026-12-20) | 再生OK |

- 確認したのは再生できることです。この版のスクリプトでのチャプタ頭出しの確認は記録していません (multiAVCHD 製で、チャプタがナビに認識されることは過去に確認済み)。
- SD カードの容量・規格は記録していません。
- `timecode.txt` のチャプタがすべて `00:00:00.000` の出力 (Git Bash に `bc` が無く `make_timecodes.sh` が失敗) は再生できませんでした。現在は `awk` を使い、`build_avchd.py` も不正なチャプタを拒否します。
- tsMuxeR をそのまま使っただけの出力 (バージョン `0200` のまま、拡張データなし) は、5 通りとも「サポートされているデータがありません」と表示されて再生できませんでした。

## 制限

- `build_avchd.py` はタイトル名が `output` (入力ファイル名 `output.mp4`) であることを前提にしています。別名にすると `MPL` の長さフィールドがずれる可能性があります。
- 1 本のクリップ・1 タイトルのみ。ファイルが 4GB を超える場合の分割には対応していません。
- サムネイルは固定 (上記)。

## 免責

`templates/` には multiAVCHD が出力したデータの一部が含まれます。tsMuxeR / mkvmerge / faad / aften は同梱しておらず、各自の multiAVCHD から利用します。
