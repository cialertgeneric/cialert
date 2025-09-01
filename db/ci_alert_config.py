import os
import sys

# Add project root to sys.path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../")))

import sqlite3
import pandas as pd
from model.ci_workflow_state import AlertRequest

DB_PATH = "data/ci_alerts_config.db"

def init_config_table():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS alert_config (
            topic TEXT PRIMARY KEY NOT NULL,
            companies TEXT,
            domains TEXT,
            classes TEXT,
            max_results INTEGER NOT NULL DEFAULT 10,
            drug_names TEXT,
            indications TEXT,
            trial_phases TEXT,
            regions TEXT,
            event_types TEXT,
            frequency TEXT DEFAULT '24h'
        )
    """)
    cursor.execute("PRAGMA table_info(alert_config)")
    columns = [col[1] for col in cursor.fetchall()]

    if "domains" not in columns:
        cursor.execute("ALTER TABLE alert_config ADD COLUMN domains TEXT")
    if "classes" not in columns:
        cursor.execute("ALTER TABLE alert_config ADD COLUMN classes TEXT")
    if "max_results" not in columns:
        cursor.execute("ALTER TABLE alert_config ADD COLUMN max_results INTEGER NOT NULL DEFAULT 10")
    if "drug_names" not in columns:
        cursor.execute("ALTER TABLE alert_config ADD COLUMN drug_names TEXT")
    if "indications" not in columns:
        cursor.execute("ALTER TABLE alert_config ADD COLUMN indications TEXT")
    if "trial_phases" not in columns:
        cursor.execute("ALTER TABLE alert_config ADD COLUMN trial_phases TEXT")
    if "regions" not in columns:
        cursor.execute("ALTER TABLE alert_config ADD COLUMN regions TEXT")
    if "event_types" not in columns:
        cursor.execute("ALTER TABLE alert_config ADD COLUMN event_types TEXT")
    if "frequency" not in columns:
        cursor.execute("ALTER TABLE alert_config ADD COLUMN frequency TEXT DEFAULT '24h'")
    if "change_id" not in columns:
        cursor.execute("ALTER TABLE alert_config ADD COLUMN change_id TEXT")

    conn.commit()
    conn.close()

def load_config():
    conn = sqlite3.connect(DB_PATH)
    df = pd.read_sql_query("SELECT topic, companies, domains, classes, max_results, drug_names, indications, trial_phases, regions, event_types, frequency FROM alert_config ORDER BY topic", conn)
    conn.close()
    return df

def add_config(alert: AlertRequest):
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        """
        INSERT OR REPLACE INTO alert_config 
        (topic, companies, domains, classes, max_results, drug_names, indications, trial_phases, regions, event_types, frequency, change_id) 
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            alert.topic.strip(),
            ",".join(alert.companies) if alert.companies else "",
            ",".join(alert.domains) if alert.domains else "",
            ",".join(alert.classes) if alert.classes else "",
            alert.max_results,
            ",".join(alert.drug_names) if alert.drug_names else "",
            ",".join(alert.indications) if alert.indications else "",
            ",".join(alert.trial_phases) if alert.trial_phases else "",
            ",".join(alert.regions) if alert.regions else "",
            ",".join(alert.event_types) if alert.event_types else "",
            alert.frequency,
            alert.change_id
        )
    )
    conn.commit()
    conn.close()

def update_config(alert: AlertRequest):
    delete_config(alert)
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        """
        INSERT OR REPLACE INTO alert_config 
        (topic, companies, domains, classes, max_results, drug_names, indications, trial_phases, regions, event_types, frequency, change_id)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            alert.topic.strip(),
            ",".join(alert.companies) if alert.companies else "",
            ",".join(alert.domains) if alert.domains else "",
            ",".join(alert.classes) if alert.classes else "",
            alert.max_results,
            ",".join(alert.drug_names) if alert.drug_names else "",
            ",".join(alert.indications) if alert.indications else "",
            ",".join(alert.trial_phases) if alert.trial_phases else "",
            ",".join(alert.regions) if alert.regions else "",
            ",".join(alert.event_types) if alert.event_types else "",
            alert.frequency,
            alert.change_id
        )
    )
    conn.commit()
    conn.close()

def delete_config(alert: AlertRequest):
    conn = sqlite3.connect(DB_PATH)
    conn.execute("DELETE FROM alert_config WHERE topic=?", (alert.topic.strip(),))
    conn.commit()
    conn.close()

def delete_other_change_ids(valid_change_id: str):
    """
    Delete all rows not associated with the current change_id.
    """
    conn = sqlite3.connect(DB_PATH)
    conn.execute("DELETE FROM alert_config WHERE change_id != ?", (valid_change_id,))
    conn.commit()
    conn.close()