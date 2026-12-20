# mp4_avchd

複数の MP4 を連結し、動画ごとにチャプタを付けた AVCHD フォルダ (`AVCHD/`) に変換するスクリプト集です。
SD カードのルート直下に `AVCHD` フォルダを置くと、AVCHD 対応のカーナビ (Panasonic CN-R300D で確認) がビデオとして再生し、チャプタ送りで動画の頭に飛べます。

[multiAVCHD](http://www.multiavchd.com/) の「Panasonic Viera TV / Camcorder (SDHC) (NTSC)」モードで GUI 操作していた処理を、
ffmpeg と [tsMuxeR](https://github.com/justdan96/tsMuxer) を直接呼び出して自動化しています。multiAVCHD のインストールは不要です。

> **対象は限定的です。** multiAVCHD の上記モードと同等の、1 タイトル・1 クリップの構成だけを作ります。
> - 映像: 720x480 / 29.97fps / H.264。入力は 720x480 に拡縮され、16:9 のフラグを付けます
> - 音声: AC3 128kbps / 48kHz ステレオ
> - チャプタ: 入力 mp4 1 本につき 1 つ (各動画の頭)
> - Windows のみ (`tsMuxeR.exe` を使います)

## クイックスタート

基本は、次の 3 つのコマンドです。

```
make install/uv    # uv (Python のパッケージ管理) を入れる。入れたらターミナルを開き直す
make setup         # 環境構築: tsMuxeR 2.7.0 の取得 + 開発・テスト用ツールの導入 (初回だけ)
make run           # 00.orig/ の mp4 を連結して、チャプタ付きの AVCHD を 03.avchd/AVCHD に作る
```

手順:

1. 必要なものを用意します (次の節)。
2. `git clone https://github.com/nmori1984/mp4_avchd.git` して、そのフォルダに移ります。
3. `make install/uv` を実行し、ターミナルを開き直します。
4. `make setup` を実行します (初回だけ)。
5. 変換したい mp4 を `00.orig/<好きな名前のフォルダ>/` に置きます (例: `00.orig/1/a.mp4`、`00.orig/1/b.mp4`)。
6. `make run` を実行します。できた `03.avchd/AVCHD` を、SD カードのルートにフォルダごとコピーしてください。

### 必要なもの

- Windows
- Python 3.10 以上 (変換は標準ライブラリだけで動きます)
- ffmpeg / ffprobe (PATH 上。`libx264` と `ac3` エンコーダを含むビルド)
- make: 無ければ cmd.exe で `winget install --id ezwinports.make -e` を実行し、ターミナルを開き直します。
- uv と tsMuxeR 2.7.0: 上の `make install/uv` と `make setup` で入ります。

`make setup` の中身は、`python setup_tools.py` (tsMuxeR 公式リポジトリ justdan96/tsMuxer、Apache-2.0 のリリース `tsMuxer-2.7.0-win64.zip` (約 1.5MB) を取得し、SHA256 を確認して、`tsMuxeR.exe` だけを `tools/` に置く) と、`uv sync` (開発・テスト用の ruff / pytest / numpy を `.venv` に入れる) です。
uv が PATH に無いときは、案内を出して止まります。別の場所の tsMuxeR を使う場合は、`--tsmuxer PATH` か環境変数 `AVCHD_TSMUXER` で指定します。

## 使い方

`make run` は、`00.orig/` の mp4 を次の順で処理します。mp4 は、サブフォルダ名と、その中のファイル名の順に連結されます。

1. 各 mp4 の映像の長さからフレーム数を求め、各動画の開始時刻を `work/timecode.txt` に書きます。
2. ffmpeg の concat フィルタで、mp4 から直接つないで `work/output.mp4` を作ります (中間ファイルなし、エンコードは 1 回)。各動画は 720x480 / 29.97fps に揃え、音量は動画ごとに `loudnorm` で正規化します。各チャプタの位置にはキーフレームを入れます。AC3 音声 (`work/audio.ac3`) も、同じ音声から直接作ります。
3. `build_avchd.py` で `03.avchd/AVCHD` を作り、チャプタと出力ファイルを確認します。

途中で失敗すると非 0 で終了します。原因を直して同じコマンドで再実行できます。

フォルダは変数で変えられます。

```
make run INPUT=D:/videos/mp4 OUTPUT=D:/out
make run INPUT=D:/videos/mp4 WORKDIR=D:/tmp/w OUTPUT=D:/out
```

| 変数 | 意味 | 既定 |
|---|---|---|
| `INPUT` | mp4 のあるフォルダ。`INPUT/*/*.mp4`、無ければ `INPUT/*.mp4` | `00.orig` |
| `WORKDIR` | `output.mp4` `audio.ac3` `filter.txt` `timecode.txt` を作る作業フォルダ (無ければ作る) | `work` |
| `OUTPUT` | 出力先。`OUTPUT/AVCHD` ができる | `03.avchd` |

`00.orig/`、`work/`、`03.avchd/` は `.gitignore` 済みです。

### make を使わずに実行する

`make run` は `uv run python convert.py -i 00.orig -w work -o 03.avchd` と同じです。uv も make も使わず、`python convert.py` を直接実行することもできます (標準ライブラリだけで動きます)。

### convert.py のオプション

`convert.py` の引数と環境変数です。引数 > 環境変数 > 既定 の順で決まります (`make run` は引数 `-i` `-w` `-o` を渡します)。

| 引数 | 環境変数 | 意味 | 既定 |
|---|---|---|---|
| `-i DIR` | `MP4_AVCHD_INPUT` | mp4 のあるフォルダ。`DIR/*/*.mp4`、無ければ `DIR/*.mp4` | `<作業>/00.orig` |
| `-w DIR` または位置引数 | `MP4_AVCHD_WORKDIR` | `output.mp4` `audio.ac3` `filter.txt` `timecode.txt` を作る作業フォルダ (無ければ作る) | カレントフォルダ |
| `-o DIR` | `MP4_AVCHD_OUTPUT` | 出力先。`DIR/AVCHD` ができる | `<作業>/03.avchd` |
| (なし) | `MP4_AVCHD_NOW` | 作成日時を `YYYY-MM-DD,HH:MM:SS` で固定 (回帰テスト用) | 現在時刻 |
| (なし) | `AVCHD_BUILD_OPTS` | `build_avchd.py` へ渡す追加オプション | なし |

```
python convert.py D:\videos\work                            # 作業フォルダだけ指定
python convert.py -i D:\videos\mp4 -w D:\tmp\w -o D:\out     # 入力・作業・出力を別々に指定
set MP4_AVCHD_INPUT=D:\videos\mp4 && python convert.py        # 環境変数で指定 (cmd.exe)
```

相対パスで指定した `-i` と `-o` は、コマンドを実行した場所が基準です。

### build_avchd.py を単独で使う

連結済みの `output.mp4` とチャプタの一覧があれば、`build_avchd.py` だけで AVCHD を作れます。

```
python build_avchd.py output.mp4 timecode.txt 出力先 [--require-keyframes] [--now YYYY-MM-DD,HH:MM:SS]
```

`timecode.txt` は 1 行 1 チャプタ (`HH:MM:SS.mmm`)。先頭は `00:00:00.000` で、以降は増加している必要があります。
このときチャプタの位置に映像のキーフレームが無いと、カーナビでチャプタが手前にずれます (下の「チャプタの仕組み」)。`--require-keyframes` を付けると、無い場合に警告ではなくエラーにします。
その他のオプションは `python build_avchd.py -h` を見てください。

## 仕組み

multiAVCHD のログと出力ファイルを解析して、次の処理を再現しています。

1. AC3 128kbps を作る (`convert.py` は loudnorm 後の音声から直接作ります。`build_avchd.py` だけを使うときは、mp4 の AAC から ffmpeg で作ります)
2. `tsMuxeR --blu-ray` で BDMV (`.m2ts` / `.clpi` / `.mpls` / `index.bdmv` / `MovieObject.bdmv`) を作る。チャプタは `--custom-chapters` で渡す。映像は mp4 を直接渡します (tsMuxeR 2.7.0 は mp4 を読めます。mkv 経由と出力はバイト単位で同じ)
3. AVCHD 向けの後処理。これが無いとカーナビで「サポートされているデータがありません」と表示されます
   - 全ファイルのバージョン文字列を `0200` から `0100` に変更
   - `CPI` に 94 バイトの固定拡張データを追加し、ClipInfo のアスペクト比を 16:9 (`0x30`) に揃える
   - `MPL` に `PLEX` 拡張 (作成日時、タイトル、チャプタ名 `HH:MM:SS`) を追加
   - `INDEX.BDM` と `MOVIEOBJ.BDM` は固定テンプレート (`INDEX.BDM` は日時のみ可変)
   - 8.3 形式のファイル名 (`.MTS` `.CPI` `.MPL` `.BDM`) にして `BACKUP/` にも同じものを置く
   - `IISVPL/00000.VPL` は `MPL` のコピー、`details.txt` を生成
4. `AVCHDTN` (サムネイル DB) と `HDAVCTN` は、固定ファイルをコピー

`templates/` の中身は、multiAVCHD が 30 秒・2 チャプタの動画から出力したファイルの一部です。サムネイルは別の動画のものなので、カーナビのメニュー画像は実際の映像と一致しませんが、再生には影響しません。

同じ入力・同じ AC3 音声・同じ作成日時なら、`AVCHD` フォルダ内の全ファイルが multiAVCHD の出力と**バイト単位で一致**することを確認しています (`multiAVCHD.log` / `.mpf` を除く)。ただし tsMuxeR 2.7.0 を使う既定の構成では、tsMuxeR 1.10.6 (multiAVCHD 同梱) と出力が少し違います。違いは次のとおりで、`build_avchd.py` が吸収します。
- CLPI の末尾に空の拡張領域が付く
- アスペクト比のバイト位置が 2 バイトずれる (パターンで探して `0x30` にします)
- PAT/PMT/PCR パケットの挿入頻度が違う
- MPLS の値が一部違う

### チャプタの仕組み

**キーフレーム。** カーナビは、チャプタの位置ではなく**その直前のキーフレーム**から再生を始めます。x264 の既定では、キーフレームは 250 フレーム (約 8.34 秒) ごとにしか入りません。クリップの頭がキーフレームでないと、チャプタは前のクリップの終わりに着地します (検証では最大 8 秒近く手前)。
そこで `convert.py` は、最終のエンコードで各チャプタの位置に IDR フレームを強制的に入れます (`-force_key_frames`)。`build_avchd.py --require-keyframes` で、チャプタ位置にキーフレームが無いと失敗します。

**タイムコード。** `timecodes.py` が、各動画のフレーム数の合計から開始位置を決めます。誤差が溜まらないようにしています。
- 各動画の長さ (ffprobe) を、30000/1001 fps の最も近いフレーム数にします (ffmpeg の `fps` フィルタと同じ丸め)。実際のエンコードでは、各動画をちょうどそのフレーム数にそろえます (足りなければ最後のコマを複製し、多ければ切ります)。開始位置はフレーム数の整数の合計なので、エンコード前に決まり、誤差も溜まりません。
- ミリ秒表記にするときは切り上げます。切り捨てると、フレーム境界の手前 (前の動画の最後のコマ) にチャプタが置かれることがあるためです。
- `convert.py` は、合計の長さと `output.mp4` の映像の長さを突き合わせ、0.1 秒以上違えば中断します。

**音声の同期。** 各動画の音声は、`loudnorm` のあとで映像と同じ長さ (フレーム数ぶん) にそろえてから連結します (短ければ無音で埋め、長ければ切ります)。音声だけが前に詰まらないので、後ろのクリップほど音が早くなることはありません。測定では、チャプタ位置での音のずれは -17〜+6ms で、累積しません (AC3/AAC の 1 フレームは 21〜32ms)。

**音声の変換回数。** `loudnorm` のあと、AC3 への非可逆変換は 1 回だけです (AAC を経由しません)。`output.mp4` の AAC は確認用で、AVCHD には使いません。

### multiAVCHD の部品を使う (従来構成)

mkv への変換、AC3 の作成、tsMuxeR は、multiAVCHD 同梱のものでも動かせます。multiAVCHD をインストール済みの場合に、同じ出力をバイト単位で再現するためのものです。

| 部品 | 既定 | multiAVCHD 同梱の部品を使うとき |
|---|---|---|
| mp4 -> mkv | しない (mp4 を直接渡す)。`--mkv ffmpeg` で `ffmpeg -c copy` | `--mkv mkvmerge` |
| AAC -> AC3 (`build_avchd.py` 単体) | `ffmpeg -c:a ac3 -b:a 128k` | `--audio aften` (faad + aften) |
| tsMuxeR | 2.7.0 (`tools/`) | `--tsmuxer C:\multiAVCHD\tools\tsMuxeR.exe` (1.10.6) |

`MULTIAVCHD_TOOLS` (既定 `C:\multiAVCHD\tools`) は、この構成のときだけ使います。`convert.py` では `AVCHD_BUILD_OPTS="--audio aften --mkv mkvmerge --tsmuxer ..."` で渡します。
AC3 のビット列は、multiAVCHD と同じ `faad` + `aften -b 128` を使っても、multiAVCHD の出力とは一致しませんでした (どちらも有効な AC3 128kbps で、再生には影響しません)。

## 動作確認

| 項目 | 内容 |
|---|---|
| OS | Windows 11 Home 10.0.26300 |
| Python | 3.10.10 |
| ffmpeg | 2023-07-19 git-efa6cec759 (gyan.dev full build)。AC3 のバイト列はエンコーダのバージョンで変わります |
| tsMuxeR | 2.7.0 (既定)。1.10.6 (multiAVCHD v4.1 build 771 同梱) も確認 |
| カーナビ | Panasonic CN-R300D |
| SD カード | 8GB、FAT32 |

実機 (CN-R300D) で確認した結果です。

| 内容 | 結果 |
|---|---|
| multiAVCHD 製 (30 秒 / 2 チャプタ) | 再生OK |
| 従来構成 (aften / mkvmerge / tsMuxeR 1.10.6) の出力 (30 秒 / 2 チャプタと、約 44 分 / 14 チャプタ) | 再生OK |
| 既定の構成 (ffmpeg の AC3 と mkv、tsMuxeR 2.7.0)。75 秒・3 チャプタのテスト映像 | 再生OK、チャプタ送り・音もOK。途中の構成 (AC3 だけ ffmpeg、tsMuxeR だけ 2.7.0 など) も同様 |
| ド・レ・ミ 20 クリップ (下記) の、チャプタ位置にキーフレームが無い版 | **NG**: 2 番目のチャプタは前のクリップの末尾約 2 秒前、3 番目は約 5 秒前、4 番目は約 7 秒前から再生された |
| 同、各チャプタ位置にキーフレームを入れた版 (現在の仕様) | **OK**: 先頭を含め 20 個すべてで、頭から「ド・レ・ミ」が正しく流れた (ただし下の「制限」の 0.1 秒を除く) |
| チャプタがすべて `00:00:00.000` の `timecode.txt` | NG (再生できない)。現在は不正なチャプタを拒否します |
| tsMuxeR の出力をそのまま使った (後処理なし) | NG (「サポートされているデータがありません」) |

**ド・レ・ミ 20 クリップ**: ド (1 秒・赤画面・262Hz)、レ (1 秒・緑・294Hz)、ミ (20 秒・青・330Hz) の動画を 20 本に複製し、10.9 秒 ×5、14.9 秒 ×5、13.9 秒 ×5、18.9 秒 ×5 に切り出して連結した約 293 秒・20 チャプタの動画です (`tests/solfege.py`)。チャプタ送りで、どこでも頭から「ド・レ・ミ」が 1 秒間隔で始まるはずです。

約 44 分の実データを、既定の構成で作った出力の実機確認はしていません。

## 開発・テスト

Python のパッケージ管理には [uv](https://docs.astral.sh/uv/) を使います。依存は `pyproject.toml` の `dev` グループ (ruff / pytest / numpy)、版の固定は `uv.lock` です。変換そのものは標準ライブラリだけで動くので、uv は開発・テストにだけ要ります。

```
make install/uv   # uv を入れる (winget)。入れたらターミナルを開き直す
make setup        # 環境構築 (初回だけ): tsMuxeR の取得 + uv sync で .venv に開発用ツールを入れる
                  # uv が PATH に無いと、最初に英語の案内を出して止まる (make install/uv の後はターミナルを開き直す)
make lint         # 構文チェック + ruff
make test         # pytest。単体テスト + smoke + solfege (約 2 分)。実機は不要
```

テストのスクリプトもすべて Python で、Git Bash などのシェルは要りません。

- `make` が無い場合 (Windows には既定で入っていません): cmd.exe で `winget install --id ezwinports.make -e` を実行し、ターミナルを開き直します。
- make を使わない場合は、次のとおりです。
  ```
  winget install --id astral-sh.uv -e
  python setup_tools.py
  uv sync
  uv run python tests/lint.py
  uv run pytest
  ```
- uv の設定は `pyproject.toml` にあります (ruff と pytest の設定、`dev` グループ)。このリポジトリはパッケージではないので、`uv sync` はビルドやインストールをせず、依存だけを `.venv` に入れます。

`make test` が実行するテスト (個別には `python -m pytest tests/test_smoke.py` のように実行できます):

| ファイル | 内容 |
|---|---|
| `tests/test_timecodes.py` | タイムコード計算の単体テスト (外部ツール不要) |
| `tests/test_smoke.py` | ダミーの mp4 3 本 (20.0 秒 / 25.9 秒 / 30.8 秒、29.97 / 23.976 / 29.97fps) から `convert.py` を通しで実行 (約 20 秒) |
| `tests/test_solfege.py` | ド・レ・ミ 20 クリップ (約 1 分) を AVCHD 化し、`tests/solfege_check.py` で各チャプタの映像・音・キーフレームの位置を測る |
| `tests/test_regress.py` | 再生確認済みの出力とのバイト比較 (メンテナ向け。`make regress`。下記) |

- `test_smoke.py` が確認すること: 中間ファイル (AVI) を作らず、入力 mp4 が残る / `timecode.txt` が 0・約 20・約 45 秒で、合計が `output.mp4` の映像の長さと 1 フレーム以内で一致する / MPL のチャプタ名 / `build_avchd.py` を失敗させると非 0 で終わる / multiAVCHD が無い状態でも通る。環境変数 `BASELINE_REF=<git の ref>` を付けると、その版の `build_avchd.py` (multiAVCHD 同梱の部品を使う版に限る) の出力ともバイト比較します (multiAVCHD が必要)。
- `solfege_check.py` が確認すること: すべてのチャプタ位置にキーフレームがある / 映像の頭がチャプタの直後 (0〜1 フレーム未満) / 音の頭がチャプタの ±40ms 以内 / 後ろのチャプタほどずれが増えない。
- 実機でチャプタ送りを確認するためのド・レ・ミの AVCHD は、`python tests/solfege.py 作業フォルダ` で作れます (`作業フォルダ/out/AVCHD`)。

**回帰テスト (`make regress`)**: 再生確認済みの出力とバイト比較する、メンテナ向けのテストです。比較対象 (multiAVCHD で作った出力など) はこのリポジトリに含まれないので、環境変数 `T30` (30 秒版) と `CHILD` (44 分版) で場所を指定します (必要なファイルは `tests/test_regress.py` の先頭を見てください)。

## 制限

- `build_avchd.py` は、タイトル名が `output` (入力ファイル名 `output.mp4`) であることを前提にしています。別名にすると `MPL` の長さフィールドがずれる可能性があります。`convert.py` は常に `output.mp4` を使います。
- 2 番目以降のチャプタでは、頭の約 0.1 秒間、前のクリップの終わりの音が鳴ります。PC での測定では、音の頭はチャプタの ±20ms 以内です。MTS 内で音声が映像より先に多重化されていて、カーナビがチャプタ位置のキーフレームから読み始めたとき、映像より早い時刻の音声も再生しているためと推測しています (未確認)。
- 1 本のクリップ・1 タイトルのみです。ファイルが 4GB を超える場合の分割には対応していません。
- サムネイルは固定です (上記)。
- mp4 のファイル名に `'` が含まれると `convert.py` は中断します。
- `convert.py` は、全ての mp4 を 1 つの ffmpeg に入力します。数百本のような非常に多い場合は未検証です。
- 入力 mp4 の音量は `loudnorm` で正規化されます。

## 免責とライセンス

このスクリプト集は無保証です。作成した SD カードの再生は、お使いのカーナビ・SD カードで必ず確認してください。

`convert.py` は入力の mp4 を削除しません。ただし、`-o` や `-w` に既存のフォルダを指定すると、中身が上書きされることがあります (`<出力>/AVCHD` は作り直します)。

`templates/` には、multiAVCHD が出力したデータの一部が含まれます。tsMuxeR は同梱せず、`setup_tools.py` が公式リリース (justdan96/tsMuxer 2.7.0、Apache-2.0) から取得します。tsMuxeR の公式リポジトリは 2025 年 4 月にアーカイブされており、更新は止まっています。
multiAVCHD 同梱の mkvmerge / faad / aften / tsMuxeR 1.10.6 は同梱しておらず、使う場合は各自の multiAVCHD から利用します。

このリポジトリは [Apache License 2.0](LICENSE) です。
