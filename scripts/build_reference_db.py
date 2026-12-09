"""
=============================================================
TNEA Career Insight Navigator — Reference DB Builder
=============================================================
Extracts ONLY public read-only TNEA reference tables
(colleges, college_info, branches, cutoffs) into
database/tnea_reference.db so production never ships
local student/user records.
"""

import os
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
SOURCE_DB = BASE_DIR / "database" / "tnea.db"
TARGET_DB = BASE_DIR / "database" / "tnea_reference.db"
REFERENCE_TABLES = ("colleges", "college_info", "branches", "cutoffs")


def build_reference_db(source_path: Path = SOURCE_DB, target_path: Path = TARGET_DB) -> dict:
    if not source_path.exists():
        raise FileNotFoundError(f"Source database not found: {source_path}")

    tmp_path = target_path.with_suffix(".db.tmp")
    if tmp_path.exists():
        tmp_path.unlink()

    src = sqlite3.connect(str(source_path))
    dst = sqlite3.connect(str(tmp_path))

    counts = {}
    try:
        for table in REFERENCE_TABLES:
            row = src.execute(
                "SELECT sql FROM sqlite_master WHERE type='table' AND name=?",
                (table,),
            ).fetchone()
            if not row or not row[0]:
                raise RuntimeError(f"Missing required reference table: {table}")

            dst.execute(row[0])
            rows = src.execute(f"SELECT * FROM [{table}]").fetchall()
            if rows:
                placeholders = ",".join(["?"] * len(rows[0]))
                dst.executemany(f"INSERT INTO [{table}] VALUES ({placeholders})", rows)
            counts[table] = len(rows)

        # Helpful read indexes for recommendation, search, and trend queries
        dst.execute("CREATE INDEX IF NOT EXISTS idx_colleges_code ON colleges(college_code)")
        dst.execute("CREATE INDEX IF NOT EXISTS idx_college_info_code ON college_info(college_code)")
        dst.execute("CREATE INDEX IF NOT EXISTS idx_branches_college ON branches(college_code, branch_code)")
        dst.execute("CREATE INDEX IF NOT EXISTS idx_cutoffs_lookup ON cutoffs(college_code, branch_code, year)")
        dst.execute("CREATE INDEX IF NOT EXISTS idx_cutoffs_year_branch ON cutoffs(year, branch_code)")
        dst.commit()
    finally:
        src.close()
        dst.close()

    if target_path.exists():
        target_path.unlink()
    os.replace(tmp_path, target_path)
    return counts


if __name__ == "__main__":
    result = build_reference_db()
    print("Built database/tnea_reference.db successfully:")
    for tbl, cnt in result.items():
        print(f"  - {tbl}: {cnt} rows")
