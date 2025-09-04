import time
import sqlite3
import pandas as pd
from datetime import datetime, timedelta, timezone
from model.ci_workflow_state import AlertRequest
from workflow.ci_workflow import execute_ci_workflow

DB_PATH = "data/ci_alerts_config.db"
SLEEP_INTERVAL = 3600  # 1 hour

# Track last run times for each topic
last_run_times = {}

def load_alert_configs():
    print("Loading alert configs from DB...")
    conn = sqlite3.connect(DB_PATH)
    df = pd.read_sql_query("SELECT * FROM alert_config", conn)
    conn.close()
    print(f"Loaded {len(df)} configs")
    return df.set_index('topic')

def convert_to_alert_request(row: pd.Series) -> AlertRequest:
    print(f"Converting row to AlertRequest: topic={row.name}")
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
        change_id=str(row.get('change_id', '')),
    )

def parse_frequency(freq: str) -> timedelta:
    """Convert '4h', '1d', '3d' into timedelta"""
    freq = (freq or "").strip().lower()
    print(f"Parsing frequency: {freq}")
    if freq.endswith("h"):  # hours
        try:
            hours = int(freq[:-1])
            return timedelta(hours=hours)
        except ValueError:
            return timedelta(days=1)
    elif freq.endswith("d"):  # days
        try:
            days = int(freq[:-1])
            return timedelta(days=days)
        except ValueError:
            return timedelta(days=1)
    else:
        return timedelta(days=1)

def main():
    print("Background frequency-based runner started...")
    while True:
        try:
            df = load_alert_configs()
            now = datetime.now(timezone.utc)
            print(f"Checking configs at {now}")

            for topic, row in df.iterrows():
                freq = row.get("frequency", "1d")
                interval = parse_frequency(freq)
                print(f"Topic={topic}, Frequency={freq}, Interval={interval}")

                last_run = last_run_times.get(topic)
                if not last_run:
                    print(f"First run for {topic}")
                if not last_run or now - last_run >= interval:
                    alert_request = convert_to_alert_request(row)
                    print(f"Running workflow for topic={topic} (freq={freq})")
                    execute_ci_workflow(alert_request=alert_request)
                    last_run_times[topic] = now
                else:
                    print(f"Skipping {topic}, last run at {last_run}")
        except Exception as e:
            print(f"Error in main loop: {e}")

        print(f"Sleeping for {SLEEP_INTERVAL} seconds...")
        time.sleep(SLEEP_INTERVAL)

if __name__ == "__main__":
    main()

