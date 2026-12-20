#!/usr/bin/env python
"""MP4 + チャプタ -> multiAVCHD(Panasonic SDHC NTSC)互換のAVCHDを tsMuxeR 直接実行で作る。

使い方: python build_avchd.py output.mp4 timecode.txt OUTDIR [--ac3 file] [--now YYYY-MM-DD,HH:MM:SS]
OUTDIR/AVCHD/ ができる(SDカード直下にコピーするフォルダ)。

multiAVCHD(Panasonic SDHC NTSCモード)の出力との差分調査で判明した仕様:
 - tsMuxeR(--blu-ray)出力のバージョン文字列は 0200 -> AVCHDは 0100 に直す
 - CPI末尾に94byteの固定拡張データを足す(+ClipInfoの1byte補正)
 - MPLに"PLEX"拡張(作成日時、タイトル"output (multiAVCHD)"、チャプタ名HH:MM:SS)を足す
 - INDEX.BDM / MOVIEOBJ.BDM は固定テンプレート(INDEXは日時のみ可変)
"""
import sys, os, shutil, subprocess, struct, tempfile, datetime, math

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.environ.get("MULTIAVCHD_TOOLS", r"C:\multiAVCHD\tools")  # tsMuxeR/mkvmerge/faad/aften の場所
TEMPLATES = os.path.join(HERE, "templates")  # ref1 から切り出したテンプレート


def run(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, **kw)
    if r.returncode:
        raise SystemExit("failed: %s\n%s" % (cmd, r.stderr.decode(errors="replace")[-800:]))
    return r


def bcd(n):
    return int("%02d" % n, 16)


def stamp_bytes(dt):  # 1e 20 26 12 19 12 09 33
    return bytes([0x1E, bcd(dt.year // 100), bcd(dt.year % 100), bcd(dt.month), bcd(dt.day),
                  bcd(dt.hour), bcd(dt.minute), bcd(dt.second)])


def load(name):
    with open(os.path.join(TEMPLATES, name), "rb") as f:
        return f.read()


def hhmmss(t):  # "00:03:56.336" -> "00:03:56"
    return t.strip().split(".")[0]


def patch_mpl(base, chapters, dt):
    """base: tsMuxeR(blu-ray)のMPL。chapters: ['00:00:00.000',...]"""
    tmpl = load("ref1_ext_mpl.bin")      # ref1(2チャプタ)のMPL拡張部(offset 0xb8以降)
    old_stamp = load("ref1_stamp.bin")
    new_stamp = stamp_bytes(dt)
    n = len(chapters)
    # テンプレートのチャプタ名ブロックを探す
    key = struct.pack(">IH", 2 + 66 * 2, 2)
    p = tmpl.index(key)
    head = tmpl[:p]; ent0 = tmpl[p + 6:p + 6 + 66]; ent1 = tmpl[p + 6 + 66:p + 6 + 132]; tail = tmpl[p + 6 + 132:]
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
    # 長さフィールド(ref1の値 + delta): ext全長-4 / PLEX長 / PLEX内オフセット
    def addat(pos, v):
        cur = struct.unpack(">I", ext[pos:pos + 4])[0]
        assert cur == v, (pos, hex(cur), hex(v))
        ext[pos:pos + 4] = struct.pack(">I", v + delta)
    addat(0, 0x20A)
    pl = bytes(ext).index(b"PLEX")
    addat(pl - 4, 0x1F6)
    addat(pl + 12, 0x1CE)
    ext = bytes(ext).replace(old_stamp, new_stamp)
    out = bytearray(base)
    out[4:8] = b"0100"
    out[0x10:0x14] = struct.pack(">I", len(base))
    return bytes(out) + ext


def patch_cpi(base):
    out = bytearray(base)
    out[4:8] = b"0100"
    out[0x18:0x1C] = struct.pack(">I", len(base))
    assert out[0x109] == 0x20
    out[0x109] = 0x30
    return bytes(out) + load("ref1_ext_cpi.bin")


def patch_index(dt):
    d = bytearray(load("ref1_index.bin"))
    return bytes(d).replace(load("ref1_stamp.bin"), stamp_bytes(dt))


def main():
    a = sys.argv[1:]
    mp4, tc, outdir = a[0], a[1], a[2]
    ac3 = a[a.index("--ac3") + 1] if "--ac3" in a else None
    dt = datetime.datetime.now()
    if "--now" in a:
        dt = datetime.datetime.strptime(a[a.index("--now") + 1], "%Y-%m-%d,%H:%M:%S")
    chapters = [l.strip() for l in open(tc) if l.strip()]
    secs = [sum(float(x) * m for x, m in zip(c.split(":"), (3600, 60, 1))) for c in chapters]
    if not chapters or secs[0] != 0 or any(b <= a for a, b in zip(secs, secs[1:])):
        raise SystemExit("invalid chapters in %s (先頭は0、以降は単調増加が必要): %s" % (tc, chapters))
    mp4 = os.path.abspath(mp4)
    work = tempfile.mkdtemp(prefix="avchdwork_")
    w = lambda n: os.path.join(work, n)
    # 1. mp4 -> mkv (multiAVCHDと同じ)
    run([TOOLS + r"\mkvmerge.exe", "-o", w("output_new.mkv"), mp4])
    # 2. AAC -> faad(wav) -> aften(AC3 128k)
    if ac3 is None:
        run(["ffmpeg", "-y", "-v", "error", "-i", mp4, "-vn", "-c:a", "copy", "-f", "adts", w("a.aac")])
        run([TOOLS + r"\faad.exe", "-o", w("a.wav"), w("a.aac")])
        run([TOOLS + r"\aften.exe", "-b", "128", w("a.wav"), w("a.ac3")])
        ac3 = w("a.ac3")
    # 3. tsMuxeR
    meta = ("MUXOPT --no-pcr-on-video-pid --new-audio-pes --blu-ray --vbr --custom-chapters=%s  --split-size=4000MiB  --vbv-len=500 \n"
            'V_MPEG4/ISO/AVC, "%s", insertSEI, contSPS, track=1, lang=eng, fps=29.970\n'
            'A_AC3, "%s", lang=und\n') % (";".join(chapters), w("output_new.mkv"), os.path.abspath(ac3))
    open(w("m.meta"), "w").write(meta)
    run([TOOLS + r"\tsMuxeR.exe", w("m.meta"), w("bdmv")])
    S = w("bdmv") + r"\BDMV"
    # 4. 組み立て
    root = os.path.join(outdir, "AVCHD")
    shutil.rmtree(root, ignore_errors=True)
    B = os.path.join(root, "BDMV")
    for d in ("STREAM", "CLIPINF", "PLAYLIST", "BACKUP\\CLIPINF", "BACKUP\\PLAYLIST", "AVCHDTN", "HDAVCTN", "IISVPL"):
        os.makedirs(os.path.join(root if d in ("AVCHDTN", "HDAVCTN", "IISVPL") else B, d))
    rd = lambda p: open(os.path.join(S, p), "rb").read()
    mpl = patch_mpl(rd(r"PLAYLIST\00000.mpls"), chapters, dt)
    cpi = patch_cpi(rd(r"CLIPINF\00000.clpi"))
    idx = patch_index(dt)
    mob = load("ref1_movieobj.bin")
    shutil.move(S + r"\STREAM\00000.m2ts", B + r"\STREAM\00000.MTS")
    for pre in ("", "BACKUP\\"):
        open(os.path.join(B, pre + r"PLAYLIST\00000.MPL"), "wb").write(mpl)
        open(os.path.join(B, pre + r"CLIPINF\00000.CPI"), "wb").write(cpi)
        open(os.path.join(B, pre + "INDEX.BDM"), "wb").write(idx)
        open(os.path.join(B, pre + "MOVIEOBJ.BDM"), "wb").write(mob)
    open(os.path.join(root, r"IISVPL\00000.VPL"), "wb").write(mpl)
    # 5. サムネイル類(暫定: ref由来の固定ファイルをコピー)
    for n in ("AVCHDTN\\THUMB.TDT", "AVCHDTN\\THUMB.TID", "HDAVCTN\\00000-001000.jpg", "HDAVCTN\\00000-001001.jpg", "HDAVCTN\\00000-001002.jpg"):
        shutil.copy(os.path.join(TEMPLATES, n.replace("\\", "_")), os.path.join(root, n))
    pr = run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=duration", "-of", "csv=p=0", mp4])
    dur = int(float(pr.stdout.decode().strip()) - 2 * 1001 / 30000)  # multiAVCHDのDURSは動画長-2フレーム
    name = os.path.splitext(os.path.basename(mp4))[0]
    open(os.path.join(root, "details.txt"), "w", newline="").write(
        "%s;%02d:%02d:%02d;AVC;AC3;http://www.imdb.com/find?s=all&q=%s" % (name, dur // 3600, dur // 60 % 60, dur % 60, name) + "\r\n")
    shutil.rmtree(work, ignore_errors=True)
    print("done:", root)


main()
