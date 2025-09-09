from datetime import datetime
import sqlite3
from typing import List, Optional, Dict

class CIAlertDB:
    def __init__(self, db_path: str = "data/ci_alerts.db"):
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self._create_table()

    def _create_table(self):
        
        cursor = self.conn.cursor()
        self.conn.execute("""
        CREATE TABLE IF NOT EXISTS ci_alerts (
            date TEXT NOT NULL,
            company TEXT NOT NULL,
            item TEXT NOT NULL,
            item_class TEXT NOT NULL,
            category TEXT NOT NULL,
            event_type TEXT NOT NULL,
            confidence_score REAL NOT NULL CHECK(confidence_score >= 0.0 AND confidence_score <= 10.0),
            summary TEXT NOT NULL,
            source TEXT NOT NULL,
            version INTEGER DEFAULT 1,
            tags TEXT,
            risk_flags TEXT,
            is_critical INTEGER DEFAULT 0,
            PRIMARY KEY (date, company, item)
        )
        """)

        cursor.execute("PRAGMA table_info(ci_alerts)")
        columns = [col[1] for col in cursor.fetchall()]
        if "url" not in columns:
            cursor.execute("ALTER TABLE ci_alerts ADD COLUMN url TEXT")

        if "alert_type" not in columns:
            cursor.execute("""
                ALTER TABLE ci_alerts ADD COLUMN alert_type TEXT DEFAULT 'Market'
            """)
            cursor.execute("""
                UPDATE ci_alerts SET alert_type = 'Market' WHERE alert_type IS NULL
            """)

        self.conn.commit()

    def insert_alert(self, alert: Dict):
        """Insert a CIAlert record, replacing existing one if same PK exists."""

        if hasattr(alert, "model_dump"):  
            alert = alert.model_dump()

        print(alert)

        self.conn.execute("""
        INSERT OR REPLACE INTO ci_alerts (
            date, company, item, item_class, category,
            event_type, confidence_score, summary, source, version,
            tags, risk_flags, is_critical, url, alert_type
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            alert["date"],
            alert["company"],
            alert["item"],
            alert["item_class"],
            alert["category"],
            ",".join(alert["event_type"]),
            alert["confidence_score"],
            alert["summary"],
            alert["source"],
            alert.get("version", 1),
            ",".join(alert.get("tags", [])) if alert.get("tags") else None,
            ",".join(alert.get("risk_flags", [])) if alert.get("risk_flags") else None,
            1 if alert.get("is_critical", False) else 0,
            alert.get("url"),
            alert.get("alert_type", "Market")
        ))
        self.conn.commit()

    def get_alerts(
        self,
        company: Optional[str] = None,
        category: Optional[str] = None,
        min_score: float = 0.0,
        limit: int = 100
    ) -> List[Dict]:
        query = "SELECT * FROM ci_alerts WHERE confidence_score >= ?"
        params = [min_score]

        if company:
            query += " AND company = ?"
            params.append(company)
        if category:
            query += " AND category = ?"
            params.append(category)

        query += " ORDER BY date DESC LIMIT ?"
        params.append(limit)

        cur = self.conn.cursor()
        cur.execute(query, tuple(params))
        columns = [desc[0] for desc in cur.description]
        return [dict(zip(columns, row)) for row in cur.fetchall()]

    def get_alert_list(
        self, date: str, company: str, item: str
    ) -> List[Dict]:

        cur = self.conn.cursor()
        cur.execute("""SELECT * FROM ci_alerts
                WHERE date = ? AND company = ? AND item = ?
            """, (date, company, item))
        columns = [desc[0] for desc in cur.description]
        return [dict(zip(columns, row)) for row in cur.fetchall()]

    def delete_alert(self, date: str, company: str, item: str):
        """Delete alert by primary key."""
        date_object = datetime.strptime(str(date), '%Y-%m-%d')
        formatted_date = date_object.strftime('%B %-d, %Y')
        print(formatted_date, company, item)
        print(self.get_alert_list(formatted_date, company, item))
        self.conn.execute("""
        DELETE FROM ci_alerts
        WHERE date = ? AND company = ? AND item = ?
        """, (formatted_date, company, item))
        self.conn.commit()

    def close(self):
        self.conn.close()

