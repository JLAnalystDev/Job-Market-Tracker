
"""Initialize the SQLite database from SQL/schema.sql."""

import sqlite3
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[1]
DATABASE_PATH = ROOT_DIR / "Data" / "jobs.db"
SCHEMA_PATH = ROOT_DIR / "SQL" / "schema.sql"


def main() -> None:
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    schema = SCHEMA_PATH.read_text(encoding="utf-8")

    with sqlite3.connect(DATABASE_PATH) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.executescript(schema)

    print(f"Initialized database: {DATABASE_PATH}")


if __name__ == "__main__":
    main()
