"""SQLite persistence helpers for POLES."""
import json
import sqlite3
from datetime import datetime


def initialize_database(db_path):
    """Create the evaluations table if needed and return a connection."""
    conn = sqlite3.connect(db_path, check_same_thread=False)
    cursor = conn.cursor()
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS evaluations(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id TEXT,
        assessment TEXT,
        score REAL,
        categories TEXT,
        timestamp TEXT
    )
    """)
    conn.commit()
    return conn


def save_evaluation(conn, user_id, assessment, score, categories):
    """Save one evaluation in the local SQLite database."""
    cursor = conn.cursor()
    cursor.execute("""
    INSERT INTO evaluations
        (user_id, assessment, score, categories, timestamp)
    VALUES (?, ?, ?, ?, ?)
    """, (
        user_id,
        assessment,
        score,
        json.dumps(categories),
        datetime.now().isoformat()
    ))
    conn.commit()
