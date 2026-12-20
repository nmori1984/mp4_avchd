#!/usr/bin/env python
"""MP4 + チャプタ -> multiAVCHD(Panasonic SDHC NTSCモード)互換のAVCHDを tsMuxeR 直接実行で作る。

使い方: python build_avchd.py output.mp4 timecode.txt OUTDIR [--ac3 file] [--now YYYY-MM-DD,HH:MM:SS]
         [--audio aften|ffmpeg] [--mkv none|ffmpeg|mkvmerge] [--tsmuxer PATH] [--require-keyframes]
 --audio  AC3の作り方。ffmpeg=ffmpegのAC3エンコーダ(既定) / aften=multiAVCHD同梱のfaad+aften
 --mkv    mp4->mkv変換。none=変換せず tsMuxeR に mp4 を直接渡す(既定) / ffmpeg=ffmpeg -c copy / mkvmerge=multiAVCHD同梱
 --tsmuxer tsMuxeR.exe の場所。省略時は 環境変数 AVCHD_TSMUXER、無ければ tools/tsMuxeR.exe (setup_tools.py で取得)、
          それも無ければ MULTIAVCHD_TOOLS 内 (従来の multiAVCHD 同梱版 1.10.6)
 --require-keyframes  チャプタ位置に映像のキーフレーム(IDR)が無いとき、警告ではなくエラーにする (convert.py が指定)
          カーナビはチャプタ位置の直前のキーフレームから再生を始めるため、無いと前のクリップの終わりから再生される
 multiAVCHD は --audio aften / --mkv mkvmerge を選んだときだけ必要(従来方式の再現用)
OUTDIR/AVCHD/ ができる(SDカード直下にコピーするフォルダ)。

multiAVCHD(Panasonic SDHC NTSCモード)の出力との差分調査で判明した仕様:
 - tsMuxeR(--blu-ray)出力のバージョン文字列は 0200 -> AVCHDは 0100 に直す
 - CPI末尾に94byteの固定拡張データを足す(+ClipInfoのアスペクト比を16:9に揃える)
 - MPLに"PLEX"拡張(作成日時、タイトル"output (multiAVCHD)"、チャプタ名HH:MM:SS)を足す
 - INDEX.BDM / MOVIEOBJ.BDM は固定テンプレート(INDEXは日時のみ可変)
"""
import argparse
import datetime
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATES = os.path.join(HERE, "templates")  # multiAVCHD の出力 (ref1) から切り出したテンプレート
TOOLS = os.environ.get("MULTIAVCHD_TOOLS", r"C:\multiAVCHD\tools")  # 従来方式 (aften / mkvmerge / 1.10.6) 用
FRAME = 1001 / 30000  # 29.97fps の1フレームの秒数
KEY_TOLERANCE = 0.0167  # チャプタとキーフレームが「同じ位置」とみなす差 (約半フレーム)
HMS = (3600, 60, 1)


def find_tsmuxer():
    env = os.environ.get("AVCHD_TSMUXER")
    if env and not os.path.isfile(env):  # 明示指定が間違っているときは他へ逃げない
        raise SystemExit(f"AVCHD_TSMUXER の tsMuxeR.exe が見つかりません: {env}")
    for c in (env, os.path.join(HERE, "tools", "tsMuxeR.exe"), os.path.join(TOOLS, "tsMuxeR.exe")):
        if c and os.path.isfile(c):
            return c
    raise SystemExit("tsMuxeR.exe が見つかりません。python setup_tools.py で取得するか、--tsmuxer / AVCHD_TSMUXER で指定してください")


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, check=False)
    if r.returncode:
        raise SystemExit(f"failed: {cmd}\n{r.stderr.decode(errors='replace')[-800:]}")
    return r


def read_bytes(path):
    with open(path, "rb") as f:
        return f.read()


def write_bytes(path, data):
    with open(path, "wb") as f:
        f.write(data)


def load(name):
    return read_bytes(os.path.join(TEMPLATES, name))


def bcd(n):
    return int(f"{n:02d}", 16)


def stamp_bytes(dt):  # 1e 20 26 12 19 12 09 33
    return bytes([0x1E, bcd(dt.year // 100), bcd(dt.year % 100), bcd(dt.month), bcd(dt.day),
                  bcd(dt.hour), bcd(dt.minute), bcd(dt.second)])


def hhmmss(t):  # "00:03:56.336" -> "00:03:56"
    return t.strip().split(".")[0]


def to_seconds(t):
    return sum(float(x) * m for x, m in zip(t.split(":"), HMS, strict=True))


def read_chapters(path):
    """timecode.txt を読んで検証する。先頭は 0、以降は単調増加。"""
    with open(path, encoding="utf-8") as f:
        chapters = [ln.strip() for ln in f if ln.strip()]
    secs = [to_seconds(c) for c in chapters]
    if not chapters or secs[0] != 0 or any(b <= a for a, b in zip(secs, secs[1:], strict=False)):
        raise SystemExit(f"invalid chapters in {path} (先頭は0、以降は単調増加が必要): {chapters}")
    return chapters


def patch_mpl(base, chapters, dt):
    """base: tsMuxeR(blu-ray)のMPL。chapters: ['00:00:00.000',...]"""
    tmpl = load("ref1_ext_mpl.bin")      # ref1(2チャプタ)のMPL拡張部(offset 0xb8以降)
    old_stamp = load("ref1_stamp.bin")
    new_stamp = stamp_bytes(dt)
    n = len(chapters)
    # テンプレートのチャプタ名ブロックを探す
    key = struct.pack(">IH", 2 + 66 * 2, 2)
    p = tmpl.index(key)
    head = tmpl[:p]
    ent0 = tmpl[p + 6:p + 6 + 66]
    ent1 = tmpl[p + 6 + 66:p + 6 + 132]
    tail = tmpl[p + 6 + 132:]
    entries = b""
    for i, ch in enumerate(chapters):
        e = bytearray(ent0 if i == 0 else ent1)
        e[8:10] = struct.pack(">H", i)
        lab = ("  " + hhmmss(ch)).encode()
        assert len(lab) == 10
        li = bytes(e).index(b"  00:00:")
        e[li:li + 10] = lab
        entries += bytes(e)
    delta = 66 * (n - 2)
    ext = bytearray(head + struct.pack(">IH", 2 + 66 * n, n) + entries + tail)

    def addat(pos, v):  # 長さフィールド(ref1の値 + delta)
        cur = struct.unpack(">I", ext[pos:pos + 4])[0]
        assert cur == v, (pos, hex(cur), hex(v))
        ext[pos:pos + 4] = struct.pack(">I", v + delta)

    addat(0, 0x20A)  # ext全長-4
    pl = bytes(ext).index(b"PLEX")
    addat(pl - 4, 0x1F6)  # PLEX長
    addat(pl + 12, 0x1CE)  # PLEX内オフセット
    ext = bytes(ext).replace(old_stamp, new_stamp)
    out = bytearray(base)
    out[4:8] = b"0100"
    out[0x10:0x14] = struct.pack(">I", len(base))
    return bytes(out) + ext


def patch_cpi(base):
    # tsMuxeR 2.x の CLPI は末尾に空の拡張領域(ExtensionData_start != 0)が付く。1.10.6 は 0
    ext_start = struct.unpack(">I", base[0x18:0x1C])[0]
    if ext_start:
        assert set(base[ext_start:]) <= {0}, "unexpected CLPI extension data"
        base = base[:ext_start]
    out = bytearray(base)
    out[4:8] = b"0100"
    out[0x18:0x1C] = struct.pack(">I", len(base))
    # 映像のコーディング情報 (H.264=0x1b, 29.97fps=0x34 の次の1byte の上位4bitがアスペクト比: 2=4:3, 3=16:9)。
    # multiAVCHD の出力は 16:9(0x30)。tsMuxeR は入力の SAR によって 0x20 か 0x30 を出すので、0x30 に揃える
    # (1.10.6 では 0x109。2.x ではずれるのでパターンで探す)
    m = list(re.finditer(rb"\x1b\x34[\x20\x30]", base))
    assert len(m) == 1, "video coding info not found in CLPI"
    out[m[0].end() - 1] = 0x30
    return bytes(out) + load("ref1_ext_cpi.bin")


def patch_index(dt):
    return load("ref1_index.bin").replace(load("ref1_stamp.bin"), stamp_bytes(dt))


def check_keyframes(mp4, chapters, require):
    """各チャプタ位置 (±半フレーム) に映像のキーフレームがあるか確認する。"""
    r = run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time,flags", "-of", "csv=p=0", mp4])
    pk = sorted((float(a), f) for a, f in (ln.split(",")[:2] for ln in r.stdout.decode().split() if "," in ln))
    t0 = pk[0][0]
    keys = [t - t0 for t, f in pk if "K" in f]
    bad = [c for c in chapters if not any(abs(k - to_seconds(c)) <= KEY_TOLERANCE for k in keys)]
    if bad:
        msg = "キーフレームが無いチャプタ: " + ", ".join(bad)
        if require:
            raise SystemExit(msg + "\n(カーナビは直前のキーフレームから再生するため、チャプタが前のクリップの終わりに着地します)")
        print("警告: " + msg, file=sys.stderr)


def verify_output(root, chapters):
    """生成物の最終確認。問題があれば SystemExit(非0)。convert.py はこの成功後にだけ AVI を削除する。"""
    bdmv = os.path.join(root, "BDMV")
    need = [r"STREAM\00000.MTS", r"CLIPINF\00000.CPI", r"PLAYLIST\00000.MPL", "INDEX.BDM", "MOVIEOBJ.BDM"]
    paths = [os.path.join(bdmv, n) for n in need] + [os.path.join(bdmv, "BACKUP", n) for n in need[1:]]
    paths += [os.path.join(root, r"IISVPL\00000.VPL"), os.path.join(root, "details.txt")]
    for p in paths:
        if not os.path.isfile(p) or os.path.getsize(p) == 0:
            raise SystemExit(f"verify failed: missing or empty: {p}")
    if os.path.getsize(paths[0]) % 192:
        raise SystemExit("verify failed: MTS size is not a multiple of 192 bytes")
    mpl_path = os.path.join(bdmv, r"PLAYLIST\00000.MPL")
    mpl = read_bytes(mpl_path)
    pos = 0
    for c in chapters:  # チャプタ名が順に MPL に入っていること(全部 00:00:00 の事故の検出)
        lab = b"  " + hhmmss(c).encode()
        pos = mpl.find(lab, pos)
        if pos < 0:
            raise SystemExit(f"verify failed: chapter {lab.decode()!r} not found in MPL")
        pos += len(lab)
    if mpl.count(b"  00:00:00") != 1 and len(chapters) > 1:
        raise SystemExit("verify failed: duplicated 00:00:00 chapter in MPL")
    copies = ((mpl_path, os.path.join(bdmv, r"BACKUP\PLAYLIST\00000.MPL")),
              (mpl_path, os.path.join(root, r"IISVPL\00000.VPL")),
              (os.path.join(bdmv, r"CLIPINF\00000.CPI"), os.path.join(bdmv, r"BACKUP\CLIPINF\00000.CPI")))
    for a, b in copies:
        if read_bytes(a) != read_bytes(b):
            raise SystemExit(f"verify failed: {a} != {b}")


def make_ac3(mp4, audio, work):
    """mp4 の音声から AC3 128kbps を作る。"""
    ac3 = os.path.join(work, "a.ac3")
    if audio == "ffmpeg":
        run(["ffmpeg", "-y", "-v", "error", "-i", mp4, "-vn", "-c:a", "ac3", "-b:a", "128k", "-ar", "48000", "-ac", "2", ac3])
    else:  # multiAVCHD と同じ faad -> aften
        aac, wav = os.path.join(work, "a.aac"), os.path.join(work, "a.wav")
        run(["ffmpeg", "-y", "-v", "error", "-i", mp4, "-vn", "-c:a", "copy", "-f", "adts", aac])
        run([TOOLS + r"\faad.exe", "-o", wav, aac])
        run([TOOLS + r"\aften.exe", "-b", "128", wav, ac3])
    return ac3


def make_mkv(mp4, mkv_tool, work):
    if mkv_tool == "none":  # tsMuxeR 2.7.0 は mp4 を直接読める (mkv 経由と出力はバイト単位で同じ)
        return mp4
    mkv = os.path.join(work, "output_new.mkv")
    if mkv_tool == "mkvmerge":  # multiAVCHD と同じ
        run([TOOLS + r"\mkvmerge.exe", "-o", mkv, mp4])
    else:
        run(["ffmpeg", "-y", "-v", "error", "-i", mp4, "-map", "0:v:0", "-c", "copy", "-f", "matroska", mkv])
    return mkv


def assemble(src, root, chapters, dt):
    """tsMuxeR の出力 src/BDMV から、AVCHD フォルダ root を組み立てる。"""
    bdmv = os.path.join(root, "BDMV")
    shutil.rmtree(root, ignore_errors=True)
    for d in ("STREAM", "CLIPINF", "PLAYLIST", r"BACKUP\CLIPINF", r"BACKUP\PLAYLIST"):
        os.makedirs(os.path.join(bdmv, d))
    for d in ("AVCHDTN", "HDAVCTN", "IISVPL"):
        os.makedirs(os.path.join(root, d))
    s = os.path.join(src, "BDMV")
    mpl = patch_mpl(read_bytes(os.path.join(s, r"PLAYLIST\00000.mpls")), chapters, dt)
    cpi = patch_cpi(read_bytes(os.path.join(s, r"CLIPINF\00000.clpi")))
    index, movieobj = patch_index(dt), load("ref1_movieobj.bin")
    shutil.move(os.path.join(s, r"STREAM\00000.m2ts"), os.path.join(bdmv, r"STREAM\00000.MTS"))
    for pre in ("", "BACKUP\\"):
        write_bytes(os.path.join(bdmv, pre + r"PLAYLIST\00000.MPL"), mpl)
        write_bytes(os.path.join(bdmv, pre + r"CLIPINF\00000.CPI"), cpi)
        write_bytes(os.path.join(bdmv, pre + "INDEX.BDM"), index)
        write_bytes(os.path.join(bdmv, pre + "MOVIEOBJ.BDM"), movieobj)
    write_bytes(os.path.join(root, r"IISVPL\00000.VPL"), mpl)
    # サムネイル類(暫定: ref由来の固定ファイルをコピー)
    for n in (r"AVCHDTN\THUMB.TDT", r"AVCHDTN\THUMB.TID", r"HDAVCTN\00000-001000.jpg", r"HDAVCTN\00000-001001.jpg",
              r"HDAVCTN\00000-001002.jpg"):
        shutil.copy(os.path.join(TEMPLATES, n.replace("\\", "_")), os.path.join(root, n))


def write_details(root, mp4):
    r = run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=duration", "-of", "csv=p=0", mp4])
    dur = int(float(r.stdout.decode().strip()) - 2 * FRAME)  # multiAVCHDのDURSは動画長-2フレーム
    name = os.path.splitext(os.path.basename(mp4))[0]
    line = f"{name};{dur // 3600:02d}:{dur // 60 % 60:02d}:{dur % 60:02d};AVC;AC3;http://www.imdb.com/find?s=all&q={name}\r\n"
    with open(os.path.join(root, "details.txt"), "w", newline="") as f:  # multiAVCHD と同じく OS の既定の文字コード
        f.write(line)


def build(args, mp4, chapters, dt, work):
    mkv = make_mkv(mp4, args.mkv, work)
    ac3 = os.path.abspath(args.ac3) if args.ac3 else make_ac3(mp4, args.audio, work)
    meta = os.path.join(work, "m.meta")
    with open(meta, "w") as f:  # tsMuxeR 1.10.6 の meta は OS の既定の文字コード (日本語 Windows では cp932)
        f.write(f"MUXOPT --no-pcr-on-video-pid --new-audio-pes --blu-ray --vbr --custom-chapters={';'.join(chapters)}"
                "  --split-size=4000MiB  --vbv-len=500 \n"
                f'V_MPEG4/ISO/AVC, "{mkv}", insertSEI, contSPS, track=1, lang=eng, fps=29.970\n'
                f'A_AC3, "{ac3}", lang=und\n')
    bdmv = os.path.join(work, "bdmv")
    run([args.tsmuxer, meta, bdmv])
    root = os.path.join(args.outdir, "AVCHD")
    assemble(bdmv, root, chapters, dt)
    write_details(root, mp4)
    verify_output(root, chapters)
    print("done:", root)


def parse_args(argv):
    p = argparse.ArgumentParser(description="MP4 + チャプタ -> multiAVCHD 互換の AVCHD (詳細はファイル先頭の説明)")
    p.add_argument("mp4")
    p.add_argument("timecode", help="チャプタ開始時刻 (1行1つ、HH:MM:SS.mmm)")
    p.add_argument("outdir", help="OUTDIR/AVCHD を作る")
    p.add_argument("--ac3", help="AC3 音声を直接指定する")
    p.add_argument("--now", help="作成日時 YYYY-MM-DD,HH:MM:SS (回帰テスト用)")
    p.add_argument("--audio", choices=("ffmpeg", "aften"), default="ffmpeg")
    p.add_argument("--mkv", choices=("none", "ffmpeg", "mkvmerge"), default="none")
    p.add_argument("--tsmuxer", help="tsMuxeR.exe の場所")
    p.add_argument("--require-keyframes", action="store_true")
    return p.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    dt = datetime.datetime.strptime(args.now, "%Y-%m-%d,%H:%M:%S") if args.now else datetime.datetime.now()
    chapters = read_chapters(args.timecode)
    args.tsmuxer = args.tsmuxer or find_tsmuxer()
    if not os.path.isfile(args.tsmuxer):
        raise SystemExit(f"tsMuxeR.exe が見つかりません: {args.tsmuxer}")
    mp4 = os.path.abspath(args.mp4)
    check_keyframes(mp4, chapters, args.require_keyframes)
    work = tempfile.mkdtemp(prefix="avchdwork_")
    try:
        build(args, mp4, chapters, dt, work)
    finally:
        shutil.rmtree(work, ignore_errors=True)  # 失敗時も作業フォルダを残さない


if __name__ == "__main__":
    main()
