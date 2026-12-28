#!/usr/bin/env python3
"""Build local seer_unity.sqlite and pvpBan.json from community mirror or user game data.

本工具不包含也不分发任何游戏官方数据。运行后将在用户本地拉取/解码游戏配置，
并生成 DeepSee R1-伊优 运行所需的 seer_unity.sqlite 与 pvpBan.json。
"""
import argparse
import os
import shutil
import sqlite3
import subprocess
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
PKG_ROOT = HERE.parent
PVPBAN_URL = "https://raw.githubusercontent.com/SeerAPI/seer-unity-assets/main/newseer/assets/game/configs/json/pvpBan.json"


def run(cmd, cwd=None):
    print("+", " ".join(map(str, cmd)), flush=True)
    subprocess.run(cmd, cwd=cwd, check=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--release", help="Release directory name (defaults to contents of ./active)")
    ap.add_argument("--skip-fetch", action="store_true", help="Reuse existing unity_bytes/ files")
    ap.add_argument("--local-bytes", type=Path, help="Copy .bytes configs from a local folder instead of downloading")
    ap.add_argument("--local-pvpban", type=Path, help="Use a local pvpBan.json instead of downloading")
    args = ap.parse_args()

    rel_name = args.release or (PKG_ROOT / "active").read_text(encoding="utf-8-sig").strip()
    rel_dir = PKG_ROOT / rel_name
    if not rel_dir.is_dir():
        raise SystemExit(f"Release directory not found: {rel_dir}")

    data_raw = HERE / "data" / "raw"
    bytes_dir = data_raw / "unity_bytes"
    json_dir = data_raw / "unity_json"
    proc_dir = HERE / "data" / "processed"
    bytes_dir.mkdir(parents=True, exist_ok=True)
    json_dir.mkdir(parents=True, exist_ok=True)
    proc_dir.mkdir(parents=True, exist_ok=True)

    if args.local_bytes:
        for p in args.local_bytes.glob("*.bytes"):
            shutil.copy2(p, bytes_dir / p.name)
    elif not args.skip_fetch:
        run([sys.executable, str(HERE / "fetch_seer_unity_bytes.py")])

    run([sys.executable, str(HERE / "decode_seer_bytes.py")])
    run([sys.executable, str(HERE / "import_seer_unity_sqlite.py")])

    db_src = proc_dir / "seer_unity.sqlite"
    items_sql = HERE / "items.sql"
    if items_sql.is_file():
        con = sqlite3.connect(db_src)
        try:
            con.executescript(items_sql.read_text(encoding="utf-8"))
            con.commit()
        finally:
            con.close()
    # Public v1.0.0 omitted tools/db_patches; install local release-compatible
    # J326/J327 seeds after the regenerated base + medicine rows.
    run([sys.executable, str(HERE / "apply_custom_seed.py")])

    pvpban_dst = json_dir / "pvpBan.json"
    if args.local_pvpban:
        shutil.copy2(args.local_pvpban, pvpban_dst)
    elif not pvpban_dst.is_file():
        print(f"+ downloading pvpBan.json -> {pvpban_dst}", flush=True)
        with urllib.request.urlopen(PVPBAN_URL, timeout=30) as r:
            pvpban_dst.write_bytes(r.read())

    # Install into release engine/ and play/ directories
    eng_db = rel_dir / "engine" / "scripts" / "data" / "processed" / "seer_unity.sqlite"
    eng_ban = rel_dir / "engine" / "scripts" / "data" / "raw" / "unity_json" / "pvpBan.json"
    play_db = rel_dir / "play" / "scripts" / "data" / "processed" / "seer_unity.sqlite"
    for p in (eng_db, eng_ban, play_db):
        p.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(db_src, eng_db)
    shutil.copy2(pvpban_dst, eng_ban)
    if play_db.exists() or play_db.is_symlink():
        play_db.unlink()
    play_db.symlink_to(os.path.relpath(eng_db, play_db.parent))
    print(f"[ok] Installed local data into {rel_dir}", flush=True)


if __name__ == "__main__":
    main()
