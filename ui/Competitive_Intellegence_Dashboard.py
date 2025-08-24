import streamlit as st
import pandas as pd
import sqlite3
from datetime import datetime, date
import re

import os,sys
# Add project root to sys.path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../")))

from model.ci_workflow_state import AlertSummaryConfig
from workflow.ci_alert_report import execute_ci_report_workflow
from db.ci_alert_db import CIAlertDB

db = CIAlertDB()

# -----------------------
# USER AUTHENTICATION
# -----------------------
# You can later move this to a secure config or environment variables
USER_CREDENTIALS = {
    "admin": {"password": "admin123", "role": "admin"},
    "john": {"password": "pass123", "role": "regular"},
}

# ---------------------------
# Markdown Parsing Function
# ---------------------------
def parse_markdown(markdown_text: str):
    """Parse markdown into structured sections."""
    sections = {
        "Subject": re.search(r"\*\*Subject\*\*:\s*(.*)", markdown_text),
        "Summary": re.search(r"\*\*Summary\*\*:(.*?)\*\*Key Findings\*\*", markdown_text, re.S),
        "Key Findings": re.search(r"\*\*Key Findings\*\*:(.*?)\*\*Strategic Impact\*\*", markdown_text, re.S),
        "Strategic Impact": re.search(r"\*\*Strategic Impact\*\*:(.*?)\*\*Implications & Next Steps\*\*", markdown_text, re.S),
        "Implications & Next Steps": re.search(r"\*\*Implications & Next Steps\*\*:(.*)", markdown_text, re.S),
    }
    return sections

system_prompt = """
You are a CI analyst in life sciences (biopharma focus), synthesizing industry news into strategic alerts.
Your task: create concise, professional CI alerts from breaking news.

Inputs:
- Breaking news text or summary: 
{news_text}
- Supporting materials (markdown text extracted from websites, list of snippets): 
{supporting_materials}
- Inovis Company information 
{inovis_kb}

Output Format (in Markdown):

**Subject**: [CI Alert]: Event title 

**Summary**: 
1–2 sentence overview (around 100 words) 

**Key Findings**: 
- Bullet 1 
- Bullet 2 
- **Bold one standout insight** 
- Bullet 4 
- Bullet 5 
- Bullet 6

**Strategic Impact**: 
Implications including one **bolded insight**; note assumptions or reinforce status quo 

**Implications & Next Steps**: 
- 1 action for INOVIS 
- 1 action for client 
- 1 decision-oriented question 

Style: Self-contained, validated, credible, no in-text citations, ready to email.
"""

def login():
    #st.title("🔐 Executive CI Alerts Login")
    st.set_page_config(page_title="Executive CI Alerts", page_icon="🅲🅸", layout="wide", initial_sidebar_state="expanded")
    st.markdown(
        """
        <h2 style="text-align:left; color:#2C3E50; font-size:18px; margin-top:30px;margin-bottom:10px;">
            🔐 Executive CI Alerts Login
        </h2>
        """,
        unsafe_allow_html=True
    )

    if "login_error" not in st.session_state:
        st.session_state.login_error = False

    username = st.text_input("Username")
    password = st.text_input("Password", type="password")
    login_btn = st.button("Login")

    if login_btn:
        if username in USER_CREDENTIALS and USER_CREDENTIALS[username]["password"] == password:
            st.session_state.logged_in = True
            st.session_state.username = username
            st.session_state.role = USER_CREDENTIALS[username]["role"]
            st.session_state.login_error = False
        else:
            st.session_state.login_error = True
            st.error("Invalid username or password")

    if st.session_state.login_error:
        st.error("Please check your credentials and try again.")

# -----------------------
# DATABASE FUNCTIONS
# -----------------------
DB_PATH = "data/ci_alerts.db"

@st.cache_data(ttl=60)
def load_alerts():
    conn = sqlite3.connect(DB_PATH)
    df = pd.read_sql_query("SELECT * FROM ci_alerts ORDER BY date DESC", conn)
    conn.close()

    if not df.empty:
        for col in ["event_type", "tags", "risk_flags"]:
            if col in df.columns:
                df[col] = df[col].apply(lambda x: x.split(',') if isinstance(x, str) and x else [])
        df['date'] = pd.to_datetime(df['date']).dt.date
    return df

# --- Executive CSS Styling ---
st.markdown("""
    <style>
        .metric-box {
            background-color: #EDEDED;
            padding: 1.2rem;
            border-radius: 12px;
            text-align: center;
            font-weight: 600;
        }
        .alert-card {
            background-color: #F5FCFF;
            padding: 1rem;
            margin-bottom: 1rem;
            border-left: 5px solid #1f77b4;
        }
        .alert-header {
            font-size: 1.1rem;
            font-weight: 600;
            margin-bottom: 0.5rem;
        }
        .tag {
            display: inline-block;
            background-color: #d9edf7;
            color: #31708f;
            padding: 2px 6px;
            margin-right: 4px;
            border-radius: 4px;
            font-size: 0.8rem;
        }
        .risk-flag {
            display: inline-block;
            background-color: #f2dede;
            color: #a94442;
            padding: 2px 6px;
            margin-right: 4px;
            border-radius: 4px;
            font-size: 0.8rem;
        }
    </style>
""", unsafe_allow_html=True)

st.markdown(
    """
    <style>
        /* Hide the sidebar collapse/expand control (with !important) */
        [data-testid="collapsedControl"] {
            display: none !important; #
        }
        /* Hide Streamlit menu, footer, and toolbar */
        #MainMenu {visibility: hidden;}  /* */
        footer {visibility: hidden;} /* */
        [data-testid="stDeployButton"] {
            pointer-events: none !important;  /* Prevent click */
            opacity: 0.5 !important;          /* Dim the button */
        }

        /* Remove top padding and margin from main content - using more general selectors */
        .block-container {
            padding-top: 0rem; /* */
            padding-bottom: 0rem;
            margin-top: 0rem;  /* */
            margin-bottom: 0rem;
        }

    </style>
    """,
    unsafe_allow_html=True
)

# st.markdown(
#     """
#         <div style="text-align:center; margin-top:40px">
#     """)

# st.markdown(
#     """
#     <div style="text-align:center; margin-top:40px;margin-bottom:20px;">
#         <img src="ci_logo.png" 
#              alt="Company Logo" width="120"><p>Competitive Intelligence System</p>
#     </div>
#     <hr class="logo-divider" style="margin-top:-20px;margin-bottom:-5px;">
#     """,
#     unsafe_allow_html=True
# )

# -----------------------
# DASHBOARD
# -----------------------
def show_dashboard():
    # --- Page config ---
    st.set_page_config(page_title="Executive CI Alerts Dashboard", page_icon="🅲🅸", layout="wide", initial_sidebar_state="expanded")

    # --- Title ---
    st.markdown(
        """
        <h2 style="text-align:left; color:#2C3E50; font-size:18px; margin-top:30px; margin-bottom:10px;">
            📊 Executive Dashboard: CI Alerts
        </h2>
        """,
        unsafe_allow_html=True
    )
    #st.title("📊 Executive Dashboard: CI Alerts")
    st.caption(f"Last updated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} | Logged in as **{st.session_state.username}** ({st.session_state.role})")
    if st.button("Logout"):
        st.session_state.clear()
        st.rerun()

    #print("Loading Alerts")
    df = load_alerts()

    if df.empty:
        st.warning("No CI alerts found in the database.")
        return

    # --- Metrics Header ---
    col1, col2, col3, col4, col5 = st.columns(5)
    with col1:
        st.markdown(f"<div class='metric-box'>🔔<br>{len(df)}<br>Total Alerts</div>", unsafe_allow_html=True)
    with col2:
        st.markdown(f"<div class='metric-box'>🏢<br>{df['company'].nunique()}<br>Companies</div>", unsafe_allow_html=True)
    with col3:
        st.markdown(f"<div class='metric-box'>📦<br>{df['category'].nunique()}<br>Categories</div>", unsafe_allow_html=True)
    with col4:
        avg_score = round(df['confidence_score'].mean(), 2)
        st.markdown(f"<div class='metric-box'>🎯<br>{avg_score}<br>Avg. Score</div>", unsafe_allow_html=True)
    with col5:
        today_count = len(df[df['date'] == date.today()])
        st.markdown(f"<div class='metric-box'>📅<br>{today_count}<br>Today</div>", unsafe_allow_html=True)

    st.divider()

    # --- Sidebar Filter ---
    with st.sidebar:
        st.markdown(
            """
            <h2 style="text-align:left; color:#2C3E50; font-size:18px; margin-top: -20px; margin-bottom:5px;">
                🔍 Filter Alerts
            </h2>
            """,
            unsafe_allow_html=True
        )
        company_filter = st.multiselect("Company", sorted(df["company"].unique()))
        item_filter = st.multiselect("Item", sorted(df["item"].unique()))
        category_filter = st.multiselect("Category", sorted(df["category"].unique()))
        event_filter = st.multiselect("Event Type", sorted(set(e for sub in df["event_type"] for e in sub)))
        min_score = st.slider("Min Confidence Score", 0.0, 10.0, 5.0, 0.1)
        max_results = st.slider("Max Results", 10, 200, 100, step=10)
        from_date = st.date_input("From Date", value=df['date'].min())
        to_date = st.date_input("To Date", value=df['date'].max())

    # --- Apply filters ---
    filtered_df = df.copy()
    filtered_df = filtered_df[(filtered_df['date'] >= from_date) & (filtered_df['date'] <= to_date)]
    if company_filter:
        filtered_df = filtered_df[filtered_df["company"].isin(company_filter)]
    if item_filter:
        filtered_df = filtered_df[filtered_df["item"].isin(item_filter)]
    if category_filter:
        filtered_df = filtered_df[filtered_df["category"].isin(category_filter)]
    if event_filter:
        filtered_df = filtered_df[filtered_df["event_type"].apply(lambda ev: any(e in ev for e in event_filter))]
    filtered_df = filtered_df[filtered_df["confidence_score"] >= min_score]
    filtered_df = filtered_df.head(max_results)

    # --- Display filtered results ---
    col_show, col_delete, col_button = st.columns([7,1.2,1.7])
    with col_show:
        st.markdown(
            f"""
            <h2 style="text-align:left; color:#2C3E50; font-size:18px; margin-bottom:10px;">
                🚨 Showing {len(filtered_df)} Alert(s)
            </h2>
            """,
            unsafe_allow_html=True
        )
    with col_delete:
        if st.button("Delete Report"):
            # Save selected alerts in session state
            st.session_state.selected_alerts = [row.to_dict() for i, row in filtered_df.iterrows() if st.session_state.get(f"alert_{i}", False)]
            if not st.session_state.selected_alerts:
                st.warning("No alerts selected for execution.")
            else:
                # Delete selected reports
                for row in st.session_state.selected_alerts:
                    #print(row["date"], row["company"], row["item"])
                    db.delete_alert(row["date"], row["company"], row["item"])

                # 🚨 Clear cached dataframe and rerun
                load_alerts.clear()
                # ✅ Reset checkbox selections
                for i in range(len(filtered_df)):
                    st.session_state[f"alert_{i}"] = False
                st.success("✅ Selected alerts deleted successfully")
                st.rerun()
    with col_button:
        if st.button("Execute Alert Summary"):
            # Save selected alerts in session state
            st.session_state.selected_alerts = [row.to_dict() for i, row in filtered_df.iterrows() if st.session_state.get(f"alert_{i}", False)]
            if not st.session_state.selected_alerts:
                st.warning("No alerts selected for execution.")
            else:
                # Navigate to summary page
                st.session_state.page = "alert_summary"
                st.rerun()

    selected_alerts = []  # List to store selected alerts

    for i, row in filtered_df.iterrows():
        tags_html = "".join(f"<span class='tag'>{t}</span>" for t in row.get('tags', []))
        risk_html = "".join(f"<span class='risk-flag'>{r}</span>" for r in row.get('risk_flags', []))

        alert_container = st.container()
        with alert_container:
            st.markdown(f"""
            <div class='alert-card'>
                <div class='alert-header'>{row['company']} – <b>{row['item']}</b> <i>({row['item_class']})</i></div>
                <div><b>Date:</b> {row['date']} | <b>Category:</b> {row['category']} | <b>Score:</b> {row['confidence_score']} | <b>Event(s):</b> {', '.join(row['event_type'])}</div>
                <div style="margin-top: 0.5rem;"><b>Summary:</b> {row['summary']}
                <a href="{row['url']}" target="_blank">🔗 Source</a></div>
                <div style="margin-top: 0.5rem;">{tags_html} {risk_html}</div>
            </div>
            """, unsafe_allow_html=True)

            # Checkbox to select this alert
            checked = st.checkbox("Select this alert", key=f"alert_{i}")
            if checked:
                selected_alerts.append(row)

    # Optional: show info about selected alerts
    if selected_alerts:
        st.info(f"{len(selected_alerts)} alert(s) selected.")

# -----------------------
# MAIN APP FLOW
# -----------------------
if "logged_in" not in st.session_state or not st.session_state.logged_in:
    login()
else:
    if st.session_state.get("page") not in ["alert_summary", "alert_report"]:
        show_dashboard()
    else:
        # --- Page flow for Alert Summary ---
        if st.session_state.get("page") == "alert_summary":
            st.title("📝 Execute Alert Summary")
            # --- Buttons in same row, close to each other ---
            col1, col2, col3 = st.columns([0.7, 0.15, 0.15])  # small widths for buttons, rest for spacing
            
            with col1:
                st.write(f"**Selected {len(st.session_state.selected_alerts)} alert(s) for processing ...**")
            with col2:
                execute_clicked = st.button("Generate Report", key="execute_alert")
            with col3:
                back_clicked = st.button("Back to Dashboard", key="back_alert")

            # Display selected alerts
            for alert in st.session_state.selected_alerts:
                tags_html = "".join(f"<span class='tag'>{t}</span>" for t in alert.get('tags', []))
                risk_html = "".join(f"<span class='risk-flag'>{r}</span>" for r in alert.get('risk_flags', []))
                alert_container = st.container()
                with alert_container:
                    st.markdown(f"""
                    <div class='alert-card'>
                        <div class='alert-header'>{alert['company']} – <b>{alert['item']}</b> <i>({alert['item_class']})</i></div>
                        <div><b>Date:</b> {alert['date']} | <b>Category:</b> {alert['category']} | <b>Score:</b> {alert['confidence_score']} | <b>Event(s):</b> {', '.join(alert['event_type'])}</div>
                        <div style="margin-top: 0.5rem;"><b>Summary:</b> {alert['summary']}
                        <a href="{alert['url']}" target="_blank">🔗 Source</a></div>
                        <div style="margin-top: 0.5rem;">{tags_html} {risk_html}</div>
                    </div>
                    """, unsafe_allow_html=True)

            # --- New Fields ---
            #st.markdown("**📝 Configure Your Alert Prompt**")
            prompt_text = st.text_area("**📝 Configure Your Alert Prompt**",
                                        value=system_prompt,
                                        height=300,
                                        help="Edit the template below to guide how breaking news will be summarized into CI alerts")
            # --- Knowledge Base Checkboxes (default checked) ---
            ##st.write("**📝 Configure Knowledge Base to enrich report**")
            use_inovis_kb = st.checkbox("Enrich with Inovis Knowledge Base", value=True)
            use_client_kb = st.checkbox("Enrich with Client Knowledge Base", value=True)

            # Divider after checkboxes
            #st.divider()

            if execute_clicked:
                config = AlertSummaryConfig(
                    selected_alerts=st.session_state.selected_alerts,
                    prompt_text=prompt_text,
                    use_inovis_kb=use_inovis_kb,
                    use_client_kb=use_client_kb,
                )

                # Store in session
                st.session_state.alert_summary_config = config
                st.success("✅ Alert summary executed with provided configuration!")
                

                st.session_state.page = "alert_report"
                # st.json(result)  # Debug/preview what’s stored

                st.rerun()

            if back_clicked:
                st.session_state.page = None
                st.session_state.alert_summary_config = None
                st.session_state.selected_alerts = None
                st.rerun()

        if st.session_state.get("page") == "alert_report":
            st.title("📝 Alert Report ...")

            # --- Buttons in same row, close to each other ---
            col1, col2 = st.columns([0.85, 0.15])  # small widths for buttons, rest for spacing
            
            with col1:
                st.write(f"**CI Report**")
            with col2:
                back_clicked = st.button("Back to Dashboard", key="back_alert")

            if back_clicked:
                st.session_state.page = None
                st.session_state.alert_summary_config = None
                st.session_state.selected_alerts = None
                st.rerun()

            with st.status("📝 Report creation in progress ...", expanded=True) as status:
            #with st.expander("", expanded=True):

                result = execute_ci_report_workflow(st.session_state.get("alert_summary_config"))
                
                #st.json(result)

                sections = parse_markdown(result.get("report_text"))

                # Display sections
                if sections["Subject"]:
                    st.subheader("📌 Subject")
                    st.markdown(sections["Subject"].group(1).strip())

                if sections["Summary"]:
                    st.subheader("📝 Summary")
                    st.markdown(sections["Summary"].group(1).strip())

                if sections["Key Findings"]:
                    st.subheader("🔑 Key Findings")
                    findings = [line.strip("- ").strip() for line in sections["Key Findings"].group(1).split("\n") if line.strip()]
                    for f in findings:
                        st.markdown(f"- {f}")

                if sections["Strategic Impact"]:
                    st.subheader("📈 Strategic Impact")
                    st.markdown(sections["Strategic Impact"].group(1).strip())

                if sections["Implications & Next Steps"]:
                    st.subheader("🚀 Implications & Next Steps")
                    steps = [line.strip("- ").strip() for line in sections["Implications & Next Steps"].group(1).split("\n") if line.strip()]
                    for s in steps:
                        st.markdown(f"- {s}")

                status.update(label="✅ Report creation completed", state="complete")

