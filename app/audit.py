"""
Audit trail — every check and every human override is persisted here.
This is the artifact a compliance/risk stakeholder actually asks for
(Round 2 'Governance' solutioning area: clear audit trail behind every decision).
"""
import sqlite3
import time
from pathlib import Path

DB_PATH = Path(__file__).parent.parent / "controlplane_audit.db"


def _connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = _connect()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts REAL,
            use_case TEXT,
            geography TEXT,
            p_score REAL,
            c_score REAL,
            r_score REAL,
            trust_score REAL,
            action TEXT,
            reason TEXT,
            hard_override INTEGER,
            human_override TEXT,
            expected_label TEXT
        )
    """)
    conn.commit()
    conn.close()


def log_check(use_case, geography, p_score, c_score, r_score, trust_score,
              action, reason, hard_override, expected_label=None) -> int:
    conn = _connect()
    cur = conn.execute(
        """INSERT INTO audit_log
           (ts, use_case, geography, p_score, c_score, r_score, trust_score,
            action, reason, hard_override, human_override, expected_label)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?)""",
        (time.time(), use_case, geography, p_score, c_score, r_score,
         trust_score, action, reason, int(hard_override), expected_label),
    )
    conn.commit()
    row_id = cur.lastrowid
    conn.close()
    return row_id


def record_human_override(entry_id: int, human_decision: str):
    conn = _connect()
    conn.execute(
        "UPDATE audit_log SET human_override = ? WHERE id = ?",
        (human_decision, entry_id),
    )
    conn.commit()
    conn.close()


def fetch_recent(limit: int = 50):
    conn = _connect()
    rows = conn.execute(
        "SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (limit,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def fetch_all():
    conn = _connect()
    rows = conn.execute("SELECT * FROM audit_log ORDER BY id ASC").fetchall()
    conn.close()
    return [dict(r) for r in rows]
