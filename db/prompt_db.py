import sqlite3
from typing import Optional
import datetime
from model.ci_workflow_state import Prompt, PromptList

DB_PATH = "data/prompts.db"


def _connect():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = _connect()
    cur = conn.cursor()
    cur.execute("""
    CREATE TABLE IF NOT EXISTS prompts (
        name TEXT PRIMARY KEY,
        content TEXT NOT NULL,
        created_at TEXT NOT NULL
    );
    """)
    conn.commit()
    conn.close()


def add_prompt(name: str, content: str) -> str:
    conn = _connect()
    cur = conn.cursor()
    now = datetime.datetime.utcnow().isoformat()
    cur.execute(
        "INSERT OR REPLACE INTO prompts (name, content, created_at) VALUES (?, ?, ?)",
        (name.strip(), content.strip(), now),
    )
    conn.commit()
    conn.close()
    return name


def get_prompts() -> PromptList:
    conn = _connect()
    cur = conn.cursor()
    cur.execute("SELECT name, content, created_at FROM prompts ORDER BY created_at DESC")
    rows = cur.fetchall()
    conn.close()
    prompts = [Prompt(**dict(r)) for r in rows]
    return PromptList(prompts=prompts)


def get_prompt(name: str) -> Optional[Prompt]:
    conn = _connect()
    cur = conn.cursor()
    cur.execute(
        "SELECT name, content, created_at FROM prompts WHERE name = ?", (name,)
    )
    row = cur.fetchone()
    conn.close()
    return Prompt(**dict(row)) if row else None


def prompt_exists(name: str) -> bool:
    conn = _connect()
    cur = conn.cursor()
    cur.execute("SELECT 1 FROM prompts WHERE name = ?", (name.strip(),))
    exists = cur.fetchone() is not None
    conn.close()
    return exists


def update_prompt(name: str, content: str) -> bool:
    conn = _connect()
    cur = conn.cursor()
    cur.execute(
        "UPDATE prompts SET content = ? WHERE name = ?",
        (content.strip(), name.strip()),
    )
    conn.commit()
    updated = cur.rowcount > 0
    conn.close()
    return updated


def delete_prompt(name: str) -> bool:
    conn = _connect()
    cur = conn.cursor()
    cur.execute("DELETE FROM prompts WHERE name = ?", (name.strip(),))
    conn.commit()
    deleted = cur.rowcount > 0
    conn.close()
    return deleted

