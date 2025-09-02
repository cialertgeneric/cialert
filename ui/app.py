import streamlit as st
import os,sys
# Add project root to sys.path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../")))

from model.ci_workflow_state import AlertSummaryConfig
from workflow.ci_alert_report import execute_ci_report_workflow
from db.ci_alert_db import CIAlertDB
from db.prompt_db import get_prompt
from util.auth import login, login_message, render_header
from util.ui_roles import has_access
from util.ci_logger import get_logger

logger = get_logger(app_module="home", app_logger="ci_ui_apps", log_file="logs/ci_ui_app.log")

st.set_page_config(
    page_title="SignaX by INOVIS",
    page_icon="favicon.png",
)

sidebar_logo = ":material/notification_important: CI Alert System"

st.logo(
    image="INOVIS-logo-alone-2025.jpg", # The main logo shown in the sidebar
    link="https://cialert.aiagentasservice.com",
    size="large"
)
pg = st.navigation([
        st.Page("pages/1_Competitive_Intellegence_Dashboard.py", title="Dashboard", icon=":material/home:"),
        st.Page("pages/2_Competitive_Configuration_Manager.py", title="SignaX Configuration", icon=":material/tune:"),
        st.Page("pages/3_Prompt_Management.py", title="Prompt", icon=":material/call_to_action:"),
        st.Page("pages/4_Competitive_intelligence_Report.py", title="Report", icon=":material/picture_as_pdf:"),
        st.Page("pages/5_Competitive_Knowledge_Base.py", title="Knowledge Base", icon=":material/library_books:"),
        st.Page("pages/6_Competitive_Intelligence_Usage.py", title="Help", icon=":material/data_usage:"),
        st.Page("pages/7_Service_Logs.py", title="Monitoring", icon=":material/monitoring:"),
        st.Page("pages/8_Record_Alert.py", title="Record Alert", icon=":material/assistant:"),
    ])

pg.run()

