import time
import sqlite3
import pandas as pd
from model.ci_workflow_state import AlertRequest
from workflow.ci_workflow import execute_ci_workflow

DB_PATH = "data/ci_alerts_config.db"
POLL_INTERVAL = 5  # seconds

def load_config_snapshot():
    conn = sqlite3.connect(DB_PATH)
    df = pd.read_sql_query("SELECT * FROM alert_config", conn)
    conn.close()
    # Add a hash column to detect changes
    df['row_hash'] = df.apply(lambda r: hash(tuple(r)), axis=1)
    return df.set_index('topic')  # Use 'topic' as index for easy comparison

def convert_to_alert_request(row: pd.Series) -> AlertRequest:
    return AlertRequest(
        topic=row.name,
        companies=[c.strip() for c in row['companies'].split(',') if c.strip()] if row['companies'] else [],
        domains=[d.strip() for d in row['domains'].split(',') if d.strip()] if row['domains'] else [],
        classes=[cl.strip() for cl in row['classes'].split(',') if cl.strip()] if row['classes'] else [],
        max_results=int(row['max_results']) if row['max_results'] else 10
    )

def convert_to_alert_request(row: pd.Series) -> AlertRequest:
    return AlertRequest(
        topic=row.name,
        companies=[c.strip() for c in str(row.get('companies', '')).split(',') if c.strip()],
        domains=[d.strip() for d in str(row.get('domains', '')).split(',') if d.strip()],
        classes=[cl.strip() for cl in str(row.get('classes', '')).split(',') if cl.strip()],
        max_results=int(row['max_results']) if pd.notna(row.get('max_results')) else 10,
        drug_names=[dn.strip() for dn in str(row.get('drug_names', '')).split(',') if dn.strip()],
        indications=[ind.strip() for ind in str(row.get('indications', '')).split(',') if ind.strip()],
        trial_phases=[tp.strip() for tp in str(row.get('trial_phases', '')).split(',') if tp.strip()],
        regions=[r.strip() for r in str(row.get('regions', '')).split(',') if r.strip()],
        event_types=[et.strip() for et in str(row.get('event_types', '')).split(',') if et.strip()],
    )


def main():
    last_snapshot = load_config_snapshot()
    print("Monitoring alert_config table...")

    while True:
        time.sleep(POLL_INTERVAL)
        current_snapshot = load_config_snapshot()

        # Detect new rows
        new_topics = set(current_snapshot.index) - set(last_snapshot.index)
        for topic in new_topics:
            row = current_snapshot.loc[topic]
            alert_request = convert_to_alert_request(row)
            print(f"Hello! New row created: {topic}")
            print(row)
            print("Converted AlertRequest:", alert_request)
            execute_ci_workflow(alert_request=alert_request)

        # Detect updated rows
        common_topics = set(current_snapshot.index) & set(last_snapshot.index)
        for topic in common_topics:
            if current_snapshot.at[topic, 'row_hash'] != last_snapshot.at[topic, 'row_hash']:
                row = current_snapshot.loc[topic]
                alert_request = convert_to_alert_request(row)
                print(f"Hello! Row updated: {topic}")
                print(row)
                print("Converted AlertRequest:", alert_request)
                execute_ci_workflow(alert_request=alert_request)

        # Update snapshot
        last_snapshot = current_snapshot

if __name__ == "__main__":
    main()

