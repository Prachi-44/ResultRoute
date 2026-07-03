"""Create and seed each distributed SQLite database from the CSV dataset."""

from __future__ import annotations


import csv
import sqlite3
from pathlib import Path

from config import BACKEND_SERVERS, DATA_DIR

DATASET = DATA_DIR / "msbte_results.csv"


CENTERS = ["Mumbai-A", "Mumbai-B", "Pune-A", "Pune-B", "Nagpur-A"]

SCHEMA = """
DROP TABLE IF EXISTS exam_forms;
DROP TABLE IF EXISTS results;
DROP TABLE IF EXISTS students;

CREATE TABLE IF NOT EXISTS students (
    roll_no TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    username TEXT UNIQUE NOT NULL,
    password TEXT NOT NULL,
    department TEXT NOT NULL,
    center TEXT NOT NULL DEFAULT 'Mumbai-A'
);

CREATE TABLE IF NOT EXISTS results (
    roll_no TEXT NOT NULL,
    semester TEXT NOT NULL,
    subject1 TEXT, marks1 INTEGER,
    subject2 TEXT, marks2 INTEGER,
    subject3 TEXT, marks3 INTEGER,
    subject4 TEXT, marks4 INTEGER,
    subject5 TEXT, marks5 INTEGER,
    total INTEGER,
    percentage REAL,
    result TEXT,
    PRIMARY KEY (roll_no, semester)
);

CREATE TABLE IF NOT EXISTS exam_forms (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    roll_no TEXT NOT NULL,
    department TEXT NOT NULL,
    exam_name TEXT NOT NULL,
    center TEXT NOT NULL,
    submitted_at TEXT DEFAULT CURRENT_TIMESTAMP
);
"""


def seed_database(db_path: str, rows: list[dict[str, str]]) -> None:
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.executescript(SCHEMA)

        for idx, row in enumerate(rows):
            center = CENTERS[idx % len(CENTERS)]
            conn.execute(
                """
                INSERT INTO students (roll_no, name, username, password, department, center)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    row["roll_no"],
                    row["name"],
                    row["username"],
                    row["password"],
                    row["department"],
                    center,
                ),
            )
            conn.execute(
                """
                INSERT INTO results (
                    roll_no, semester, subject1, marks1, subject2, marks2,
                    subject3, marks3, subject4, marks4, subject5, marks5,
                    total, percentage, result
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    row["roll_no"],
                    row["semester"],
                    row["subject1"],
                    int(row["marks1"]),
                    row["subject2"],
                    int(row["marks2"]),
                    row["subject3"],
                    int(row["marks3"]),
                    row["subject4"],
                    int(row["marks4"]),
                    row["subject5"],
                    int(row["marks5"]),
                    int(row["total"]),
                    float(row["percentage"]),
                    row["result"],
                ),
            )


def main() -> None:
    with DATASET.open(newline="", encoding="utf-8-sig") as csv_file:
        rows = list(csv.DictReader(csv_file))

    for server in BACKEND_SERVERS:
        seed_database(server["db"], rows)
        print(f"Seeded {server['id']} -> {server['db']}")


if __name__ == "__main__":
    main()
