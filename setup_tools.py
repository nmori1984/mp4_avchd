#!/usr/bin/env python3
"""tsMuxeR 2.7.0 (公式ビルド, Apache-2.0) を tools/ に取得する。multiAVCHD は不要。

  python setup_tools.py

取得元: https://github.com/justdan96/tsMuxer/releases/tag/2.7.0 (リポジトリは 2025-04 にアーカイブ済み)
"""

import hashlib
import io
import os
import urllib.request
import zipfile

VERSION = "2.7.0"
URL = f"https://github.com/justdan96/tsMuxer/releases/download/{VERSION}/tsMuxer-{VERSION}-win64.zip"
SHA256 = "e3cf117d2c6f01332188123641c63fe38ab9731ae7aa23645f6f9a261a7a301c"
TOOLS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools")


def main():
    exe, stamp = os.path.join(TOOLS, "tsMuxeR.exe"), os.path.join(TOOLS, "tsMuxeR.version")
    want = f"{VERSION} {SHA256}"
    if os.path.isfile(exe) and os.path.isfile(stamp):
        with open(stamp, encoding="utf-8") as f:
            if f.read().strip() == want:
                print(f"取得済み: tools/tsMuxeR.exe ({VERSION})")
                return
    with urllib.request.urlopen(URL, timeout=60) as r:
        data = r.read()
    if hashlib.sha256(data).hexdigest() != SHA256:
        raise SystemExit("SHA256 が一致しません。中止します")
    os.makedirs(TOOLS, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(data)) as z, open(exe, "wb") as f:
        f.write(z.read("tsMuxeR.exe"))
    with open(stamp, "w", encoding="utf-8") as f:
        f.write(want + "\n")
    print(f"tools/tsMuxeR.exe ({VERSION}) を配置しました")


if __name__ == "__main__":
    main()
