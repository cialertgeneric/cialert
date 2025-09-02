import sqlite3
from datetime import datetime

import os
import sys

# Add project root to sys.path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../")))

from model.ci_workflow_state import CIReportRecord
from typing import List, Optional

# --- Database Setup ---
DB_FILE = "data/ci_reports.db"

def init_db():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS ci_reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company TEXT NOT NULL,
            item TEXT NOT NULL,
            item_class TEXT NOT NULL,
            generated_time TEXT NOT NULL,
            report_pdf_link TEXT NOT NULL
        )
    """)
    conn.commit()
    conn.close()

def add_report(record: CIReportRecord):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("""
        INSERT INTO ci_reports (company, item, item_class, generated_time, report_pdf_link)
        VALUES (?, ?, ?, ?, ?)
    """, (
        record.company,
        record.item,
        record.item_class,
        record.generated_time.isoformat(),
        record.report_pdf_link
    ))
    conn.commit()
    conn.close()

def get_reports() -> List[CIReportRecord]:
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT company, item, item_class, generated_time, report_pdf_link FROM ci_reports ORDER BY generated_time DESC LIMIT 1000")
    rows = c.fetchall()
    conn.close()
    return [
        CIReportRecord(
            company=row[0],
            item=row[1],
            item_class=row[2],
            generated_time=datetime.fromisoformat(row[3]),
            report_pdf_link=row[4]
        )
        for row in rows
    ]

def get_report_by_company(company: str) -> Optional[CIReportRecord]:
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("""
        SELECT company, item, item_class, generated_time, report_pdf_link
        FROM ci_reports WHERE company=?
    """, (company,))
    row = c.fetchone()
    conn.close()
    if row:
        return CIReportRecord(
            company=row[0],
            item=row[1],
            item_class=row[2],
            generated_time=datetime.fromisoformat(row[3]),
            report_pdf_link=row[4]
        )
    return None

def delete_report(company: str):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("DELETE FROM ci_reports WHERE company=?", (company,))
    conn.commit()
    conn.close()

