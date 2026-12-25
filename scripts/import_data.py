#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Import the three ~40 MB source archives into the external data directory.

The skill package itself is kept under 3 MB, so the large source archives and
all generated per-province caches live in user-level directories outside it.

Usage:
    python scripts/import_data.py                   # show status only
    python scripts/import_data.py D:/raw_data       # search a folder recursively
    python scripts/import_data.py D:/31569094.zip   # unpack a bundle zip first
"""

import os
import shutil
import sys
import tempfile
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import grid_common as G

NEEDED = ["power_infrastructure_%d.zip" % y for y in G.YEARS]


def show_status(dest):
    print("外部数据目录：%s" % dest)
    ok = True
    for name in NEEDED:
        p = os.path.join(dest, name)
        if os.path.isfile(p):
            print("  [OK]   %s (%.1f MB)" % (name, os.path.getsize(p) / 1048576.0))
        else:
            print("  [缺失] %s" % name)
            ok = False
    return ok


def _copy_in(p, name, dest, imported):
    if name in imported:
        return
    target = os.path.join(dest, name)
    if os.path.isfile(target) and os.path.getsize(target) == os.path.getsize(p):
        print("  已存在，跳过：%s" % name)
    else:
        shutil.copyfile(p, target)
        print("  已导入：%s (%.1f MB)" % (name, os.path.getsize(target) / 1048576.0))
    imported.append(name)


def collect(path, dest):
    imported = []
    if os.path.isfile(path) and zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            for info in z.infolist():
                if info.is_dir():
                    continue
                name = os.path.basename(info.filename)
                if name not in NEEDED or name in imported:
                    continue
                with tempfile.NamedTemporaryFile(delete=False) as tmp:
                    tpath = tmp.name
                    with z.open(info) as src:
                        shutil.copyfileobj(src, tmp)
                try:
                    _copy_in(tpath, name, dest, imported)
                finally:
                    os.remove(tpath)
    elif os.path.isdir(path):
        for dp, _dn, fn in os.walk(path):
            for f in fn:
                if f in NEEDED and f not in imported:
                    _copy_in(os.path.join(dp, f), f, dest, imported)
    else:
        raise ValueError("路径不存在或不是目录/压缩包：" + path)
    return imported


def find_local_archives():
    """Probe common local download locations for the three-snapshot bundle.

    No network access required; this helps an agent self-provision the full
    precision archives if the user has already downloaded the Baidu Netdisk
    bundle (typically 31569094.zip) on this machine.
    """
    home = os.path.expanduser("~")
    roots = [os.path.join(home, "Downloads"), os.path.join(home, "下载"), os.getcwd()]
    found = []
    for root in roots:
        if not os.path.isdir(root):
            continue
        for dp, dn, fn in os.walk(root):
            depth = os.path.relpath(dp, root).count(os.sep)
            if depth > 2:
                dn[:] = []
                continue
            for f in fn:
                if f in NEEDED or (f.lower().endswith(".zip") and f.startswith("31569094")):
                    found.append(os.path.join(dp, f))
    return found


def main():
    dest = G.external_data_dir()
    os.makedirs(dest, exist_ok=True)
    if len(sys.argv) > 1:
        src = os.path.abspath(os.path.expanduser(sys.argv[1]))
        print("从 %s 导入…" % src)
        collect(src, dest)
    else:
        for p in find_local_archives():
            print("发现本机原始数据候选：%s" % p)
            if os.path.basename(p) in NEEDED:
                collect(p, dest)
            elif p.lower().endswith(".zip"):
                try:
                    collect(p, dest)
                except (zipfile.BadZipFile, OSError):
                    pass
    ok = show_status(dest)
    if not ok:
        print("\n内置紧凑数据包 data/grid_compact.bin 已随技能提供，无需上述原始 zip 即可正常生成地图。")
        print("如需完整高精度原始数据，请将网盘「53-输电网络中国」中的三期 zip 放到任意目录后运行 "
              "python scripts/import_data.py <目录或整包.zip>，或设置 GRID_DATA_DIR。")
        return 1
    print("\n数据齐备，可直接运行 python scripts/build_grid_map.py 安徽省")
    return 0


if __name__ == "__main__":
    sys.exit(main())
