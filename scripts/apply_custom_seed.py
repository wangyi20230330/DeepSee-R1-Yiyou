#!/usr/bin/env python3
"""Apply the reconstructed local custom_* seed and verify release invariants.

The public DeepSee release requires J326/J327 runtime tables but does not ship
the tools/db_patches seed files.  See custom_seed.sql for provenance.
"""
import argparse
import shutil
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PKG_ROOT = HERE.parent


def verify(con):
    awaken = con.execute("SELECT COUNT(*) FROM custom_awakened_race").fetchone()[0]
    combo = con.execute("SELECT COUNT(*) FROM custom_skill_combo_rules").fetchone()[0]
    routes = con.execute("SELECT COUNT(*) FROM custom_skill_selection_routes").fetchone()[0]
    static = con.execute(
        "SELECT COUNT(*) FROM custom_skill_selection_routes "
        "WHERE arg_adapter = 'skill_static_elements'"
    ).fetchone()[0]
    assert awaken == 28, f"awakened rows: {awaken}"
    assert combo == 16, f"combo rows: {combo}"
    assert routes >= 39 and static == 2, f"selection routes: {routes}, static: {static}"
    # J326: the three normalized carriers must have the trailing [5,10] values.
    for move_id in (34454, 34457, 34460):
        flat, raw = con.execute(
            "SELECT side_effect_arg, json_extract(raw_json, '$.side_effect_arg') "
            "FROM moves WHERE id = ?", (move_id,)
        ).fetchone()
        assert flat == "[100, 1, 5, 10]", (move_id, flat)
        # json_extract returns JSON text for an array of numbers.
        assert raw.replace(" ", "") == "[100,1,5,10]", (move_id, raw)
    print(f"[custom-seed] awakened={awaken} combo={combo} routes={routes} static={static}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=HERE / "data" / "processed" / "seer_unity.sqlite")
    parser.add_argument("--install", action="store_true",
                        help="also copy the patched DB into the active release engine/ and play/")
    args = parser.parse_args()
    db_src = args.db.resolve()
    if not db_src.is_file():
        raise SystemExit(f"database not found: {db_src}")
    con = sqlite3.connect(db_src)
    try:
        con.executescript((HERE / "custom_seed.sql").read_text(encoding="utf-8"))
        con.commit()
        verify(con)
    finally:
        con.close()
    if args.install:
        rel = (PKG_ROOT / "active").read_text(encoding="utf-8-sig").strip()
        rel_dir = PKG_ROOT / rel
        for target in (rel_dir / "engine" / "scripts" / "data" / "processed" / "seer_unity.sqlite",
                       rel_dir / "play" / "scripts" / "data" / "processed" / "seer_unity.sqlite"):
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists() and target.resolve() == db_src:
                continue
            shutil.copy2(db_src, target)
            print(f"[custom-seed] installed {target}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
