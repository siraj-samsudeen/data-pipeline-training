"""Reference: build silver and gold (mentors only). Trainees do this with dbt; the SQL is the same idea.

Each file in sql/ runs in name order. `{files}` becomes BUSINESS_FILES_DIR.
"""
import os
import pathlib
import sys

import duckdb


def main():
    w = duckdb.connect(os.environ["WAREHOUSE_PATH"])
    files = os.environ["BUSINESS_FILES_DIR"]
    for f in sorted(pathlib.Path(__file__).parent.glob("sql/*.sql")):
        w.execute(f.read_text().replace("{files}", files))
        print("built", f.stem)
    return 0


if __name__ == "__main__":
    sys.exit(main())
