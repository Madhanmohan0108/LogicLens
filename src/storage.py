import sqlite3
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "data" / "mistakes.db"


def init_db():
    DB_PATH.parent.mkdir(exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS mistakes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            file_path TEXT,
            language TEXT,
            logic_pattern TEXT,
            mistake TEXT,
            root_cause TEXT,
            hint TEXT
        )
    """)
    conn.commit()
    conn.close()


def log_mistake(pattern: str, mistake: str, root_cause: str, hint: str,
                 file_path: str, language: str):
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        """INSERT INTO mistakes
           (timestamp, file_path, language, logic_pattern, mistake, root_cause, hint)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (datetime.now(timezone.utc).isoformat(), file_path, language, pattern, mistake, root_cause, hint),
    )
    conn.commit()
    conn.close()


def get_stats() -> list[tuple[str, int]]:
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.execute(
        "SELECT logic_pattern, COUNT(*) as cnt FROM mistakes GROUP BY logic_pattern ORDER BY cnt DESC"
    )
    rows = cursor.fetchall()
    conn.close()
    return rows


def get_stats_by_language() -> list[tuple[str, int]]:
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.execute(
        "SELECT language, COUNT(*) as cnt FROM mistakes GROUP BY language ORDER BY cnt DESC"
    )
    rows = cursor.fetchall()
    conn.close()
    return rows