import streamlit as st
import pandas as pd
import sqlite3
from datetime import datetime, date
import re
from streamlit_autorefresh import st_autorefresh

from PIL import Image

import os,sys
# Add project root to sys.path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../../")))

from model.ci_workflow_state import AlertSummaryConfig
from workflow.ci_alert_report import execute_ci_report_workflow
from db.ci_alert_db import CIAlertDB
from db.prompt_db import get_prompt
from util.auth import login, login_message, render_header
from util.ui_roles import has_access
from util.ci_logger import get_logger

from urllib.parse import urlparse

def extract_domain(url: str) -> str:
    """
    Extract the domain name from a URL (without 'www').
    Handles URLs with or without http/https.
    
    Examples:
        https://www.curetoday.com/view/... -> curetoday.com
        http://example.org/page          -> example.org
        www.sub.domain.co.uk/page        -> sub.domain.co.uk
        curetoday.com/no-www             -> curetoday.com
    """
    # Ensure URL starts with http:// or https://
    if not url.lower().startswith(("http://", "https://")):
        url = "http://" + url

    parsed_url = urlparse(url)
    domain = parsed_url.netloc.lower()  # Extract hostname (domain + optional subdomains)

    # Remove "www." prefix if present
    if domain.startswith("www."):
        domain = domain[4:]
    
    return domain

db = CIAlertDB()

logger = get_logger(app_module="dashboard", app_logger="ci_ui_apps", log_file="logs/ci_ui_app.log")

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

# -----------------------
# DATABASE FUNCTIONS
# -----------------------
DB_PATH = "data/ci_alerts.db"

#@st.cache_data(ttl=30)
def load_alerts():
    conn = sqlite3.connect(DB_PATH)
    df = pd.read_sql_query("SELECT * FROM ci_alerts ORDER BY date, confidence_score DESC", conn)
    conn.close()

    if not df.empty:
        for col in ["event_type", "tags", "risk_flags"]:
            if col in df.columns:
                df[col] = df[col].apply(lambda x: x.split(',') if isinstance(x, str) and x else [])
        df['date'] = pd.to_datetime(df['date']).dt.date
    return df

# -----------------------
# DASHBOARD
# -----------------------
def show_dashboard():
    # --- Page config ---
    st.set_page_config(page_title="SignaX by Inovis - Executive CI Alerts Dashboard", page_icon=Image.open("assets/INOVIS-logo-alone-2025.png"), layout="wide", initial_sidebar_state="expanded")
    with st.container(height=1, border=False):
        st_autorefresh(interval=300000, key="data_refresh")

    #print("Loading Alerts")
    df = load_alerts()

    if df.empty:
        st.warning("No CI alerts found in the database.")
        return

    # --- Executive CSS Styling ---
    st.markdown("""
        <style>
            .metric-box {
                background-color: #eeeeee;
                padding: 1.2rem;
                border-radius: 12px;
                text-align: center;
                font-weight: 400;
                color: #565656;
                font-family: Aptos;
                font-size: 1 em;
            }
            .metric-box-number {
                background-color: #eeeeee;
                padding: 1.2rem;
                border-radius: 12px;
                text-align: center;
                font-weight: 500;
                color: #565656;
                font-family: Aptos;
                font-size: 1 em;
                margin-top: -20px;
            }
            .metric-today-box {
                background-color: #e6eae9;
                padding: 1.2rem;
                border-radius: 12px;
                text-align: center;
                font-weight: 400;
                color: #565656;
                font-family: Aptos;
                font-size: 1 em
            }
            .metric-today-box-number {
                background-color: #e6eae9;
                padding: 1.2rem;
                border-radius: 12px;
                text-align: center;
                font-weight: 600;
                color: #565656;
                font-family: Aptos Semi Bold;
                font-size: 2 em;
                margin-top: -20px;
            }
            .alert-card {
                background-color: #f5f7f7;
                padding: 1rem;
                margin-bottom: 1rem;
                border-left: 5px solid #77738f;
                color: #565656;
                font-family: Aptos;
            }
            .alert-header {
                font-size: 1.1rem;
                font-weight: 600;
                margin-bottom: 0.5rem;
            }
            .tag {
                display: inline-block;
                background-color: #e6eae9;
                color: #44695b;
                padding: 2px 6px;
                margin-right: 4px;
                border-radius: 4px;
                font-size: 0.8rem;
                font-family: Aptos;
            }
            .risk-flag {
                display: inline-block;
                background-color: #ececf0;
                color: #494469;
                padding: 2px 6px;
                margin-right: 4px;
                border-radius: 4px;
                font-size: 0.8rem;
                font-family: Aptos;
            }
        </style>
    """, unsafe_allow_html=True)

    # --- Metrics Header ---
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.markdown(f"<div class='metric-box-number'>{len(df)}<br class='metric-box'>Total Alerts</div>", unsafe_allow_html=True)
    with col2:
        st.markdown(f"<div class='metric-box-number'>{df['company'].nunique()}<br class='metric-box'>Companies</div>", unsafe_allow_html=True)
    with col3:
        st.markdown(f"<div class='metric-box-number'>{df['category'].nunique()}<br style='font-weight: 400;'>Categories</br></div>", unsafe_allow_html=True)
    # with col4:
    #     avg_score = round(df['confidence_score'].mean(), 2)
    #     st.markdown(f"<div class='metric-box'>{avg_score}<br>Avg. Score</div>", unsafe_allow_html=True)
    with col4:
        today_count = len(df[df['date'] == date.today()])
        st.markdown(f"<div class='metric-today-box-number'>{today_count}<br style='font-weight: 100;'>Today</div>", unsafe_allow_html=True)

    st.divider()

    # --- Sidebar Filter ---
    with st.sidebar:
        st.markdown(
            """
            <h2 style="text-align:left; color:#2C3E50; font-size:18px; margin-top: -20px; margin-bottom:5px;">
                Filter Alerts
            </h2>
            """,
            unsafe_allow_html=True
        )
        order_columns = ["date", "confidence_score", "company", "category", "item"]  # Add more if needed
        order_by = st.multiselect("Order By Columns", order_columns, default=["date"])
        order_asc = st.checkbox("Ascending Order", value=False)
        company_filter = st.multiselect("Company", sorted(df["company"].unique()))
        item_filter = st.multiselect("Item", sorted(df["item"].unique()))
        category_filter = st.multiselect("Category", sorted(df["category"].unique()))
        event_filter = st.multiselect("Event Type", sorted(set(e for sub in df["event_type"] for e in sub)))
        if has_access("alert_score"):
            min_score = st.slider("Min Confidence Score", 0.0, 10.0, 1.0, 0.1)
        max_results = st.slider("Max Results", 10, 10000, 2000, step=10)
        from_date = st.date_input("From Date", value=(df['date'].max()-pd.Timedelta(days=2)))
        to_date = st.date_input("To Date", value=date.today())
        # if from_date or to_date:
        #     load_alerts.clear()
        #     st.rerun()

    # --- Apply filters ---
    filtered_df = df.copy()
    filtered_df = filtered_df[(filtered_df['date'] >= from_date) & (filtered_df['date'] <= to_date)]
    if order_by:
        filtered_df = filtered_df.sort_values(by=order_by, ascending=order_asc)
    if company_filter:
        filtered_df = filtered_df[filtered_df["company"].isin(company_filter)]
    if item_filter:
        filtered_df = filtered_df[filtered_df["item"].isin(item_filter)]
    if category_filter:
        filtered_df = filtered_df[filtered_df["category"].isin(category_filter)]
    if event_filter:
        filtered_df = filtered_df[filtered_df["event_type"].apply(lambda ev: any(e in ev for e in event_filter))]
    filtered_df = filtered_df[filtered_df["confidence_score"] >= 0]
    filtered_df = filtered_df.head(max_results)

    
    # --- Display filtered results ---
    # col_show, col_delete, col_button = st.columns([7,1.2,1.7])
    # with col_show:
    #     st.markdown(
    #         f"""
    #         <h2 style="text-align:left; color:#2C3E50; font-size:18px; margin-top: -20px; margin-bottom:10px;">
    #             Showing {len(filtered_df)} Alert(s)
    #         </h2>
    #         """,
    #         unsafe_allow_html=True
    #     )

    # Tabs construct

    st.markdown(
    """
    <style>
    /* Tab container */
    .stTabs [role="tablist"] {
        background-color: transparent; /* keep background clean */
        border-bottom: 1px solid #e0e0e0;
        padding: 0px 0;
        margin-right: 0px !important;
        gap: 0px !important;
    }

    /* Default (unselected) tabs */
    .stTabs [role="tab"] {
        background-color: transparent;
        color: #2C3E50 !important;
        padding: 0px 24px;
        margin-right: 0px;
        border-radius: 0px 0px 0 0;
        font-weight: 500;
        border: none;
        gap: 0px !important;
    }

    /* Hover effect for inactive tabs */
    .stTabs [role="tab"]:hover {
        background-color: #f2f2f2;
        color: #2C3E50 !important;
        margin-right: 0px !important;
        gap: 0px !important;
    }

    /* Selected tab → full block style */
    .stTabs [aria-selected="true"] {
        background-color: #77738f !important; /* 🔑 primary color */
        color: #ffffff !important;           /* white text */
        font-weight: 600;
        border-radius: 0px 0px 0 0;
        padding: 0px 24px;
        margin-right: 0px !important;
        gap: 0px !important;
    }
    </style>
    """,
    unsafe_allow_html=True
)


    filter_df_market = filtered_df[(filtered_df["alert_type"] == "Market")]
    filter_df_fda = filtered_df[(filtered_df["alert_type"] == "FDA")]
    filter_df_ema = filtered_df[(filtered_df["alert_type"] == "EMA")]
    filter_df_aemps = filtered_df[(filtered_df["alert_type"] == "AEMPS")]
    filter_df_dma = filtered_df[(filtered_df["alert_type"] == "DMA")]
    filter_df_fimea = filtered_df[(filtered_df["alert_type"] == "FIMEA")]
    filter_df_cbg = filtered_df[(filtered_df["alert_type"] == "CBG")]
    filter_df_aifa = filtered_df[(filtered_df["alert_type"] == "AIFA")]
    filter_df_mpa = filtered_df[(filtered_df["alert_type"] == "MPA")]
    filter_df_infarmed = filtered_df[(filtered_df["alert_type"] == "Infarmed")]
    filter_df_ansm = filtered_df[(filtered_df["alert_type"] == "ANSM")]
    tab1, tab2, tab3, tab4, tab5, tab6, tab7, tab8, tab9, tab10, tab11 = st.tabs([
            f"Market ({len(filter_df_market)})", 
            f"FDA ({len(filter_df_fda)})", 
            f"EMA ({len(filter_df_ema)})",
            f"AEMPS ({len(filter_df_aemps)})",
            f"DMA ({len(filter_df_dma)})",
            f"FIMEA ({len(filter_df_fimea)})",
            f"CBG ({len(filter_df_cbg)})",
            f"AIFA ({len(filter_df_aifa)})",
            f"MPA ({len(filter_df_mpa)})",
            f"Infarmed ({len(filter_df_infarmed)})",
            f"ANSM ({len(filter_df_ansm)})",
        ]
    )

    with tab1:
        selected_alerts = []  # List to store selected alerts
        filtered_df = filter_df_market

        for i, row in filtered_df.iterrows():
            tags_html = "".join(f"<span class='tag'>{t}</span>" for t in row.get('tags', []))
            risk_html = "".join(f"<span class='risk-flag'>{r}</span>" for r in row.get('risk_flags', []))

            alert_container = st.container()
            with alert_container:
                if has_access("alert_score"):
                    st.markdown(f"""
                    <div class='alert-card'>
                        <div class='alert-header'>{row['company']} – <b>{row['item']}</b> <i>({row['item_class']})</i></div>
                        <div><b>Date:</b> {row['date']} | <b>Category:</b> {row['category']} | <b>Score:</b> {row['confidence_score']} | <b>Event(s):</b> {', '.join(row['event_type'])}</div>
                        <div style="margin-top: 0.5rem;color:#565656;"><b>Summary:</b> {row['summary']}
                        <a href="{row['url']}" target="_blank">{extract_domain(row['url'])}</a></div>
                        <div style="margin-top: 0.5rem;">{tags_html} {risk_html}</div>
                    </div>
                    """, unsafe_allow_html=True)
                else:
                    st.markdown(f"""
                    <div class='alert-card'>
                        <div class='alert-header'>{row['company']} – <b>{row['item']}</b> <i>({row['item_class']})</i></div>
                        <div><b>Date:</b> {row['date']} | <b>Category:</b> {row['category']} | <b>Event(s):</b> {', '.join(row['event_type'])}</div>
                        <div style="margin-top: 0.5rem;color:#565656;"><b>Summary:</b> {row['summary']}
                        <a href="{row['url']}" target="_blank">{extract_domain(row['url'])}</a></div>
                        <div style="margin-top: 0.5rem;">{tags_html} {risk_html}</div>
                    </div>
                    """, unsafe_allow_html=True)

                # Checkbox to select this alert
                checked = st.checkbox("Select this alert to generate report", key=f"alert_{i}")
                if checked:
                    selected_alerts.append(row)
                    if has_access("update_report"):
                        select_list = [row.to_dict() for i, row in filtered_df.iterrows() if st.session_state.get(f"alert_{i}", False)]
                        if len(select_list) == 1:
                            col_button, col_delete, col_blank  = st.columns([3.5, 3.1, 12])
                            with col_button:
                                if has_access("update_report"):
                                    if st.button("Execute Alert Summary", width="stretch", type="primary"):
                                        # Save selected alerts in session state
                                        st.session_state.selected_alerts = [row.to_dict() for i, row in filtered_df.iterrows() if st.session_state.get(f"alert_{i}", False)]
                                        if not st.session_state.selected_alerts:
                                            st.warning("No alerts selected for execution.")
                                        else:
                                            # Navigate to summary page
                                            logger.info("Alert has been selected for report generation", extra=st.session_state.log_extra)
                                            st.session_state.page = "alert_summary"
                                            st.rerun()
                            with col_delete:
                                if has_access("update_report"):
                                    if st.button("Delete Report"):
                                        # Save selected alerts in session state
                                        st.session_state.selected_alerts = [row.to_dict() for i, row in filtered_df.iterrows() if st.session_state.get(f"alert_{i}", False)]
                                        if not st.session_state.selected_alerts:
                                            st.warning("No alerts selected for execution.")
                                        else:
                                            # Delete selected reports
                                            for row in st.session_state.selected_alerts:
                                                print(row["date"], row["company"], row["item"])
                                                db.delete_alert(row["date"], row["company"], row["item"])

                                            # Clear cached dataframe and rerun
                                            load_alerts.clear()
                                            # Reset checkbox selections
                                            for i in range(len(filtered_df)):
                                                st.session_state[f"alert_{i}"] = False
                                            st.success("Selected alerts deleted successfully")
                                            st.rerun()
                        else:
                            st.caption("Multiple report selection not allowed, please unselect all the alert and select only one to generate report")
                    else:
                        st.caption("Access Restricted - This page contains content that is available only to users with the config role. Please contact your system administrator if you believe you should have access.")
    with tab2:
        selected_alerts = []  # List to store selected alerts
        filtered_df = filter_df_fda

        for i, row in filtered_df.iterrows():
            tags_html = "".join(f"<span class='tag'>{t}</span>" for t in row.get('tags', []))
            risk_html = "".join(f"<span class='risk-flag'>{r}</span>" for r in row.get('risk_flags', []))

            alert_container = st.container()
            with alert_container:
                if has_access("alert_score"):
                    st.markdown(f"""
                    <div class='alert-card'>
                        <div class='alert-header'>{row['company']} – <b>{row['item']}</b> <i>({row['item_class']})</i></div>
                        <div><b>Date:</b> {row['date']} | <b>Category:</b> {row['category']} | <b>Score:</b> {row['confidence_score']} | <b>Event(s):</b> {', '.join(row['event_type'])}</div>
                        <div style="margin-top: 0.5rem;color:#565656;"><b>Summary:</b> {row['summary']}
                        <a href="{row['url']}" target="_blank">{extract_domain(row['url'])}</a></div>
                        <div style="margin-top: 0.5rem;">{tags_html} {risk_html}</div>
                    </div>
                    """, unsafe_allow_html=True)
                else:
                    st.markdown(f"""
                    <div class='alert-card'>
                        <div class='alert-header'>{row['company']} – <b>{row['item']}</b> <i>({row['item_class']})</i></div>
                        <div><b>Date:</b> {row['date']} | <b>Category:</b> {row['category']} | <b>Event(s):</b> {', '.join(row['event_type'])}</div>
                        <div style="margin-top: 0.5rem;color:#565656;"><b>Summary:</b> {row['summary']}
                        <a href="{row['url']}" target="_blank">{extract_domain(row['url'])}</a></div>
                        <div style="margin-top: 0.5rem;">{tags_html} {risk_html}</div>
                    </div>
                    """, unsafe_allow_html=True)

                # Checkbox to select this alert
                checked = st.checkbox("Select this alert to generate report", key=f"alert_{i}")
                if checked:
                    selected_alerts.append(row)
                    if has_access("update_report"):
                        select_list = [row.to_dict() for i, row in filtered_df.iterrows() if st.session_state.get(f"alert_{i}", False)]
                        if len(select_list) == 1:
                            col_button, col_delete, col_blank  = st.columns([3.5, 3.1, 12])
                            with col_button:
                                if has_access("update_report"):
                                    if st.button("Execute Alert Summary", width="stretch", type="primary"):
                                        # Save selected alerts in session state
                                        st.session_state.selected_alerts = [row.to_dict() for i, row in filtered_df.iterrows() if st.session_state.get(f"alert_{i}", False)]
                                        if not st.session_state.selected_alerts:
                                            st.warning("No alerts selected for execution.")
                                        else:
                                            # Navigate to summary page
                                            logger.info("Alert has been selected for report generation", extra=st.session_state.log_extra)
                                            st.session_state.page = "alert_summary"
                                            st.rerun()
                            with col_delete:
                                if has_access("update_report"):
                                    if st.button("Delete Report"):
                                        # Save selected alerts in session state
                                        st.session_state.selected_alerts = [row.to_dict() for i, row in filtered_df.iterrows() if st.session_state.get(f"alert_{i}", False)]
                                        if not st.session_state.selected_alerts:
                                            st.warning("No alerts selected for execution.")
                                        else:
                                            # Delete selected reports
                                            for row in st.session_state.selected_alerts:
                                                print(row["date"], row["company"], row["item"])
                                                db.delete_alert(row["date"], row["company"], row["item"])

                                            # Clear cached dataframe and rerun
                                            load_alerts.clear()
                                            # Reset checkbox selections
                                            for i in range(len(filtered_df)):
                                                st.session_state[f"alert_{i}"] = False
                                            st.success("Selected alerts deleted successfully")
                                            st.rerun()
                        else:
                            st.caption("Multiple report selection not allowed, please unselect all the alert and select only one to generate report")
                    else:
                        st.caption("Access Restricted - This page contains content that is available only to users with the config role. Please contact your system administrator if you believe you should have access.")
    with tab3:
        selected_alerts = []  # List to store selected alerts
        filtered_df = filter_df_ema

        for i, row in filtered_df.iterrows():
            tags_html = "".join(f"<span class='tag'>{t}</span>" for t in row.get('tags', []))
            risk_html = "".join(f"<span class='risk-flag'>{r}</span>" for r in row.get('risk_flags', []))

            alert_container = st.container()
            with alert_container:
                if has_access("alert_score"):
                    st.markdown(f"""
                    <div class='alert-card'>
                        <div class='alert-header'>{row['company']} – <b>{row['item']}</b> <i>({row['item_class']})</i></div>
                        <div><b>Date:</b> {row['date']} | <b>Category:</b> {row['category']} | <b>Score:</b> {row['confidence_score']} | <b>Event(s):</b> {', '.join(row['event_type'])}</div>
                        <div style="margin-top: 0.5rem;color:#565656;"><b>Summary:</b> {row['summary']}
                        <a href="{row['url']}" target="_blank">{extract_domain(row['url'])}</a></div>
                        <div style="margin-top: 0.5rem;">{tags_html} {risk_html}</div>
                    </div>
                    """, unsafe_allow_html=True)
                else:
                    st.markdown(f"""
                    <div class='alert-card'>
                        <div class='alert-header'>{row['company']} – <b>{row['item']}</b> <i>({row['item_class']})</i></div>
                        <div><b>Date:</b> {row['date']} | <b>Category:</b> {row['category']} | <b>Event(s):</b> {', '.join(row['event_type'])}</div>
                        <div style="margin-top: 0.5rem;color:#565656;"><b>Summary:</b> {row['summary']}
                        <a href="{row['url']}" target="_blank">{extract_domain(row['url'])}</a></div>
                        <div style="margin-top: 0.5rem;">{tags_html} {risk_html}</div>
                    </div>
                    """, unsafe_allow_html=True)

                # Checkbox to select this alert
                checked = st.checkbox("Select this alert to generate report", key=f"alert_{i}")
                if checked:
                    selected_alerts.append(row)
                    if has_access("update_report"):
                        select_list = [row.to_dict() for i, row in filtered_df.iterrows() if st.session_state.get(f"alert_{i}", False)]
                        if len(select_list) == 1:
                            col_button, col_delete, col_blank  = st.columns([3.5, 3.1, 12])
                            with col_button:
                                if has_access("update_report"):
                                    if st.button("Execute Alert Summary", width="stretch", type="primary"):
                                        # Save selected alerts in session state
                                        st.session_state.selected_alerts = [row.to_dict() for i, row in filtered_df.iterrows() if st.session_state.get(f"alert_{i}", False)]
                                        if not st.session_state.selected_alerts:
                                            st.warning("No alerts selected for execution.")
                                        else:
                                            # Navigate to summary page
                                            logger.info("Alert has been selected for report generation", extra=st.session_state.log_extra)
                                            st.session_state.page = "alert_summary"
                                            st.rerun()
                            with col_delete:
                                if has_access("update_report"):
                                    if st.button("Delete Report"):
                                        # Save selected alerts in session state
                                        st.session_state.selected_alerts = [row.to_dict() for i, row in filtered_df.iterrows() if st.session_state.get(f"alert_{i}", False)]
                                        if not st.session_state.selected_alerts:
                                            st.warning("No alerts selected for execution.")
                                        else:
                                            # Delete selected reports
                                            for row in st.session_state.selected_alerts:
                                                print(row["date"], row["company"], row["item"])
                                                db.delete_alert(row["date"], row["company"], row["item"])

                                            # Clear cached dataframe and rerun
                                            load_alerts.clear()
                                            # Reset checkbox selections
                                            for i in range(len(filtered_df)):
                                                st.session_state[f"alert_{i}"] = False
                                            st.success("Selected alerts deleted successfully")
                                            st.rerun()
                        else:
                            st.caption("Multiple report selection not allowed, please unselect all the alert and select only one to generate report")
                    else:
                        st.caption("Access Restricted - This page contains content that is available only to users with the config role. Please contact your system administrator if you believe you should have access.")
    with tab4:
        selected_alerts = []  # List to store selected alerts
        filtered_df = filter_df_aemps

        for i, row in filtered_df.iterrows():
            tags_html = "".join(f"<span class='tag'>{t}</span>" for t in row.get('tags', []))
            risk_html = "".join(f"<span class='risk-flag'>{r}</span>" for r in row.get('risk_flags', []))

            alert_container = st.container()
            with alert_container:
                if has_access("alert_score"):
                    st.markdown(f"""
                    <div class='alert-card'>
                        <div class='alert-header'>{row['company']} – <b>{row['item']}</b> <i>({row['item_class']})</i></div>
                        <div><b>Date:</b> {row['date']} | <b>Category:</b> {row['category']} | <b>Score:</b> {row['confidence_score']} | <b>Event(s):</b> {', '.join(row['event_type'])}</div>
                        <div style="margin-top: 0.5rem;color:#565656;"><b>Summary:</b> {row['summary']}
                        <a href="{row['url']}" target="_blank">{extract_domain(row['url'])}</a></div>
                        <div style="margin-top: 0.5rem;">{tags_html} {risk_html}</div>
                    </div>
                    """, unsafe_allow_html=True)
                else:
                    st.markdown(f"""
                    <div class='alert-card'>
                        <div class='alert-header'>{row['company']} – <b>{row['item']}</b> <i>({row['item_class']})</i></div>
                        <div><b>Date:</b> {row['date']} | <b>Category:</b> {row['category']} | <b>Event(s):</b> {', '.join(row['event_type'])}</div>
                        <div style="margin-top: 0.5rem;color:#565656;"><b>Summary:</b> {row['summary']}
                        <a href="{row['url']}" target="_blank">{extract_domain(row['url'])}</a></div>
                        <div style="margin-top: 0.5rem;">{tags_html} {risk_html}</div>
                    </div>
                    """, unsafe_allow_html=True)

                # Checkbox to select this alert
                checked = st.checkbox("Select this alert to generate report", key=f"alert_{i}")
                if checked:
                    selected_alerts.append(row)
                    if has_access("update_report"):
                        select_list = [row.to_dict() for i, row in filtered_df.iterrows() if st.session_state.get(f"alert_{i}", False)]
                        if len(select_list) == 1:
                            col_button, col_delete, col_blank  = st.columns([3.5, 3.1, 12])
                            with col_button:
                                if has_access("update_report"):
                                    if st.button("Execute Alert Summary", width="stretch", type="primary"):
                                        # Save selected alerts in session state
                                        st.session_state.selected_alerts = [row.to_dict() for i, row in filtered_df.iterrows() if st.session_state.get(f"alert_{i}", False)]
                                        if not st.session_state.selected_alerts:
                                            st.warning("No alerts selected for execution.")
                                        else:
                                            # Navigate to summary page
                                            logger.info("Alert has been selected for report generation", extra=st.session_state.log_extra)
                                            st.session_state.page = "alert_summary"
                                            st.rerun()
                            with col_delete:
                                if has_access("update_report"):
                                    if st.button("Delete Report"):
                                        # Save selected alerts in session state
                                        st.session_state.selected_alerts = [row.to_dict() for i, row in filtered_df.iterrows() if st.session_state.get(f"alert_{i}", False)]
                                        if not st.session_state.selected_alerts:
                                            st.warning("No alerts selected for execution.")
                                        else:
                                            # Delete selected reports
                                            for row in st.session_state.selected_alerts:
                                                print(row["date"], row["company"], row["item"])
                                                db.delete_alert(row["date"], row["company"], row["item"])

                                            # Clear cached dataframe and rerun
                                            load_alerts.clear()
                                            # Reset checkbox selections
                                            for i in range(len(filtered_df)):
                                                st.session_state[f"alert_{i}"] = False
                                            st.success("Selected alerts deleted successfully")
                                            st.rerun()
                        else:
                            st.caption("Multiple report selection not allowed, please unselect all the alert and select only one to generate report")
                    else:
                        st.caption("Access Restricted - This page contains content that is available only to users with the config role. Please contact your system administrator if you believe you should have access.")
    with tab5:
        selected_alerts = []  # List to store selected alerts
        filtered_df = filter_df_dma

        for i, row in filtered_df.iterrows():
            tags_html = "".join(f"<span class='tag'>{t}</span>" for t in row.get('tags', []))
            risk_html = "".join(f"<span class='risk-flag'>{r}</span>" for r in row.get('risk_flags', []))

            alert_container = st.container()
            with alert_container:
                if has_access("alert_score"):
                    st.markdown(f"""
                    <div class='alert-card'>
                        <div class='alert-header'>{row['company']} – <b>{row['item']}</b> <i>({row['item_class']})</i></div>
                        <div><b>Date:</b> {row['date']} | <b>Category:</b> {row['category']} | <b>Score:</b> {row['confidence_score']} | <b>Event(s):</b> {', '.join(row['event_type'])}</div>
                        <div style="margin-top: 0.5rem;color:#565656;"><b>Summary:</b> {row['summary']}
                        <a href="{row['url']}" target="_blank">{extract_domain(row['url'])}</a></div>
                        <div style="margin-top: 0.5rem;">{tags_html} {risk_html}</div>
                    </div>
                    """, unsafe_allow_html=True)
                else:
                    st.markdown(f"""
                    <div class='alert-card'>
                        <div class='alert-header'>{row['company']} – <b>{row['item']}</b> <i>({row['item_class']})</i></div>
                        <div><b>Date:</b> {row['date']} | <b>Category:</b> {row['category']} | <b>Event(s):</b> {', '.join(row['event_type'])}</div>
                        <div style="margin-top: 0.5rem;color:#565656;"><b>Summary:</b> {row['summary']}
                        <a href="{row['url']}" target="_blank">{extract_domain(row['url'])}</a></div>
                        <div style="margin-top: 0.5rem;">{tags_html} {risk_html}</div>
                    </div>
                    """, unsafe_allow_html=True)

                # Checkbox to select this alert
                checked = st.checkbox("Select this alert to generate report", key=f"alert_{i}")
                if checked:
                    selected_alerts.append(row)
                    if has_access("update_report"):
                        select_list = [row.to_dict() for i, row in filtered_df.iterrows() if st.session_state.get(f"alert_{i}", False)]
                        if len(select_list) == 1:
                            col_button, col_delete, col_blank  = st.columns([3.5, 3.1, 12])
                            with col_button:
                                if has_access("update_report"):
                                    if st.button("Execute Alert Summary", width="stretch", type="primary"):
                                        # Save selected alerts in session state
                                        st.session_state.selected_alerts = [row.to_dict() for i, row in filtered_df.iterrows() if st.session_state.get(f"alert_{i}", False)]
                                        if not st.session_state.selected_alerts:
                                            st.warning("No alerts selected for execution.")
                                        else:
                                            # Navigate to summary page
                                            logger.info("Alert has been selected for report generation", extra=st.session_state.log_extra)
                                            st.session_state.page = "alert_summary"
                                            st.rerun()
                            with col_delete:
                                if has_access("update_report"):
                                    if st.button("Delete Report"):
                                        # Save selected alerts in session state
                                        st.session_state.selected_alerts = [row.to_dict() for i, row in filtered_df.iterrows() if st.session_state.get(f"alert_{i}", False)]
                                        if not st.session_state.selected_alerts:
                                            st.warning("No alerts selected for execution.")
                                        else:
                                            # Delete selected reports
                                            for row in st.session_state.selected_alerts:
                                                print(row["date"], row["company"], row["item"])
                                                db.delete_alert(row["date"], row["company"], row["item"])

                                            # Clear cached dataframe and rerun
                                            load_alerts.clear()
                                            # Reset checkbox selections
                                            for i in range(len(filtered_df)):
                                                st.session_state[f"alert_{i}"] = False
                                            st.success("Selected alerts deleted successfully")
                                            st.rerun()
                        else:
                            st.caption("Multiple report selection not allowed, please unselect all the alert and select only one to generate report")
                    else:
                        st.caption("Access Restricted - This page contains content that is available only to users with the config role. Please contact your system administrator if you believe you should have access.")
    with tab6:
        selected_alerts = []  # List to store selected alerts
        filtered_df = filter_df_fimea

        for i, row in filtered_df.iterrows():
            tags_html = "".join(f"<span class='tag'>{t}</span>" for t in row.get('tags', []))
            risk_html = "".join(f"<span class='risk-flag'>{r}</span>" for r in row.get('risk_flags', []))

            alert_container = st.container()
            with alert_container:
                if has_access("alert_score"):
                    st.markdown(f"""
                    <div class='alert-card'>
                        <div class='alert-header'>{row['company']} – <b>{row['item']}</b> <i>({row['item_class']})</i></div>
                        <div><b>Date:</b> {row['date']} | <b>Category:</b> {row['category']} | <b>Score:</b> {row['confidence_score']} | <b>Event(s):</b> {', '.join(row['event_type'])}</div>
                        <div style="margin-top: 0.5rem;color:#565656;"><b>Summary:</b> {row['summary']}
                        <a href="{row['url']}" target="_blank">{extract_domain(row['url'])}</a></div>
                        <div style="margin-top: 0.5rem;">{tags_html} {risk_html}</div>
                    </div>
                    """, unsafe_allow_html=True)
                else:
                    st.markdown(f"""
                    <div class='alert-card'>
                        <div class='alert-header'>{row['company']} – <b>{row['item']}</b> <i>({row['item_class']})</i></div>
                        <div><b>Date:</b> {row['date']} | <b>Category:</b> {row['category']} | <b>Event(s):</b> {', '.join(row['event_type'])}</div>
                        <div style="margin-top: 0.5rem;color:#565656;"><b>Summary:</b> {row['summary']}
                        <a href="{row['url']}" target="_blank">{extract_domain(row['url'])}</a></div>
                        <div style="margin-top: 0.5rem;">{tags_html} {risk_html}</div>
                    </div>
                    """, unsafe_allow_html=True)

                # Checkbox to select this alert
                checked = st.checkbox("Select this alert to generate report", key=f"alert_{i}")
                if checked:
                    selected_alerts.append(row)
                    if has_access("update_report"):
                        select_list = [row.to_dict() for i, row in filtered_df.iterrows() if st.session_state.get(f"alert_{i}", False)]
                        if len(select_list) == 1:
                            col_button, col_delete, col_blank  = st.columns([3.5, 3.1, 12])
                            with col_button:
                                if has_access("update_report"):
                                    if st.button("Execute Alert Summary", width="stretch", type="primary"):
                                        # Save selected alerts in session state
                                        st.session_state.selected_alerts = [row.to_dict() for i, row in filtered_df.iterrows() if st.session_state.get(f"alert_{i}", False)]
                                        if not st.session_state.selected_alerts:
                                            st.warning("No alerts selected for execution.")
                                        else:
                                            # Navigate to summary page
                                            logger.info("Alert has been selected for report generation", extra=st.session_state.log_extra)
                                            st.session_state.page = "alert_summary"
                                            st.rerun()
                            with col_delete:
                                if has_access("update_report"):
                                    if st.button("Delete Report"):
                                        # Save selected alerts in session state
                                        st.session_state.selected_alerts = [row.to_dict() for i, row in filtered_df.iterrows() if st.session_state.get(f"alert_{i}", False)]
                                        if not st.session_state.selected_alerts:
                                            st.warning("No alerts selected for execution.")
                                        else:
                                            # Delete selected reports
                                            for row in st.session_state.selected_alerts:
                                                print(row["date"], row["company"], row["item"])
                                                db.delete_alert(row["date"], row["company"], row["item"])

                                            # Clear cached dataframe and rerun
                                            load_alerts.clear()
                                            # Reset checkbox selections
                                            for i in range(len(filtered_df)):
                                                st.session_state[f"alert_{i}"] = False
                                            st.success("Selected alerts deleted successfully")
                                            st.rerun()
                        else:
                            st.caption("Multiple report selection not allowed, please unselect all the alert and select only one to generate report")
                    else:
                        st.caption("Access Restricted - This page contains content that is available only to users with the config role. Please contact your system administrator if you believe you should have access.")
    with tab7:
        selected_alerts = []  # List to store selected alerts
        filtered_df = filter_df_cbg

        for i, row in filtered_df.iterrows():
            tags_html = "".join(f"<span class='tag'>{t}</span>" for t in row.get('tags', []))
            risk_html = "".join(f"<span class='risk-flag'>{r}</span>" for r in row.get('risk_flags', []))

            alert_container = st.container()
            with alert_container:
                if has_access("alert_score"):
                    st.markdown(f"""
                    <div class='alert-card'>
                        <div class='alert-header'>{row['company']} – <b>{row['item']}</b> <i>({row['item_class']})</i></div>
                        <div><b>Date:</b> {row['date']} | <b>Category:</b> {row['category']} | <b>Score:</b> {row['confidence_score']} | <b>Event(s):</b> {', '.join(row['event_type'])}</div>
                        <div style="margin-top: 0.5rem;color:#565656;"><b>Summary:</b> {row['summary']}
                        <a href="{row['url']}" target="_blank">{extract_domain(row['url'])}</a></div>
                        <div style="margin-top: 0.5rem;">{tags_html} {risk_html}</div>
                    </div>
                    """, unsafe_allow_html=True)
                else:
                    st.markdown(f"""
                    <div class='alert-card'>
                        <div class='alert-header'>{row['company']} – <b>{row['item']}</b> <i>({row['item_class']})</i></div>
                        <div><b>Date:</b> {row['date']} | <b>Category:</b> {row['category']} | <b>Event(s):</b> {', '.join(row['event_type'])}</div>
                        <div style="margin-top: 0.5rem;color:#565656;"><b>Summary:</b> {row['summary']}
                        <a href="{row['url']}" target="_blank">{extract_domain(row['url'])}</a></div>
                        <div style="margin-top: 0.5rem;">{tags_html} {risk_html}</div>
                    </div>
                    """, unsafe_allow_html=True)

                # Checkbox to select this alert
                checked = st.checkbox("Select this alert to generate report", key=f"alert_{i}")
                if checked:
                    selected_alerts.append(row)
                    if has_access("update_report"):
                        select_list = [row.to_dict() for i, row in filtered_df.iterrows() if st.session_state.get(f"alert_{i}", False)]
                        if len(select_list) == 1:
                            col_button, col_delete, col_blank  = st.columns([3.5, 3.1, 12])
                            with col_button:
                                if has_access("update_report"):
                                    if st.button("Execute Alert Summary", width="stretch", type="primary"):
                                        # Save selected alerts in session state
                                        st.session_state.selected_alerts = [row.to_dict() for i, row in filtered_df.iterrows() if st.session_state.get(f"alert_{i}", False)]
                                        if not st.session_state.selected_alerts:
                                            st.warning("No alerts selected for execution.")
                                        else:
                                            # Navigate to summary page
                                            logger.info("Alert has been selected for report generation", extra=st.session_state.log_extra)
                                            st.session_state.page = "alert_summary"
                                            st.rerun()
                            with col_delete:
                                if has_access("update_report"):
                                    if st.button("Delete Report"):
                                        # Save selected alerts in session state
                                        st.session_state.selected_alerts = [row.to_dict() for i, row in filtered_df.iterrows() if st.session_state.get(f"alert_{i}", False)]
                                        if not st.session_state.selected_alerts:
                                            st.warning("No alerts selected for execution.")
                                        else:
                                            # Delete selected reports
                                            for row in st.session_state.selected_alerts:
                                                print(row["date"], row["company"], row["item"])
                                                db.delete_alert(row["date"], row["company"], row["item"])

                                            # Clear cached dataframe and rerun
                                            load_alerts.clear()
                                            # Reset checkbox selections
                                            for i in range(len(filtered_df)):
                                                st.session_state[f"alert_{i}"] = False
                                            st.success("Selected alerts deleted successfully")
                                            st.rerun()
                        else:
                            st.caption("Multiple report selection not allowed, please unselect all the alert and select only one to generate report")
                    else:
                        st.caption("Access Restricted - This page contains content that is available only to users with the config role. Please contact your system administrator if you believe you should have access.")
    with tab8:
        selected_alerts = []  # List to store selected alerts
        filtered_df = filter_df_aifa

        for i, row in filtered_df.iterrows():
            tags_html = "".join(f"<span class='tag'>{t}</span>" for t in row.get('tags', []))
            risk_html = "".join(f"<span class='risk-flag'>{r}</span>" for r in row.get('risk_flags', []))

            alert_container = st.container()
            with alert_container:
                if has_access("alert_score"):
                    st.markdown(f"""
                    <div class='alert-card'>
                        <div class='alert-header'>{row['company']} – <b>{row['item']}</b> <i>({row['item_class']})</i></div>
                        <div><b>Date:</b> {row['date']} | <b>Category:</b> {row['category']} | <b>Score:</b> {row['confidence_score']} | <b>Event(s):</b> {', '.join(row['event_type'])}</div>
                        <div style="margin-top: 0.5rem;color:#565656;"><b>Summary:</b> {row['summary']}
                        <a href="{row['url']}" target="_blank">{extract_domain(row['url'])}</a></div>
                        <div style="margin-top: 0.5rem;">{tags_html} {risk_html}</div>
                    </div>
                    """, unsafe_allow_html=True)
                else:
                    st.markdown(f"""
                    <div class='alert-card'>
                        <div class='alert-header'>{row['company']} – <b>{row['item']}</b> <i>({row['item_class']})</i></div>
                        <div><b>Date:</b> {row['date']} | <b>Category:</b> {row['category']} | <b>Event(s):</b> {', '.join(row['event_type'])}</div>
                        <div style="margin-top: 0.5rem;color:#565656;"><b>Summary:</b> {row['summary']}
                        <a href="{row['url']}" target="_blank">{extract_domain(row['url'])}</a></div>
                        <div style="margin-top: 0.5rem;">{tags_html} {risk_html}</div>
                    </div>
                    """, unsafe_allow_html=True)

                # Checkbox to select this alert
                checked = st.checkbox("Select this alert to generate report", key=f"alert_{i}")
                if checked:
                    selected_alerts.append(row)
                    if has_access("update_report"):
                        select_list = [row.to_dict() for i, row in filtered_df.iterrows() if st.session_state.get(f"alert_{i}", False)]
                        if len(select_list) == 1:
                            col_button, col_delete, col_blank  = st.columns([3.5, 3.1, 12])
                            with col_button:
                                if has_access("update_report"):
                                    if st.button("Execute Alert Summary", width="stretch", type="primary"):
                                        # Save selected alerts in session state
                                        st.session_state.selected_alerts = [row.to_dict() for i, row in filtered_df.iterrows() if st.session_state.get(f"alert_{i}", False)]
                                        if not st.session_state.selected_alerts:
                                            st.warning("No alerts selected for execution.")
                                        else:
                                            # Navigate to summary page
                                            logger.info("Alert has been selected for report generation", extra=st.session_state.log_extra)
                                            st.session_state.page = "alert_summary"
                                            st.rerun()
                            with col_delete:
                                if has_access("update_report"):
                                    if st.button("Delete Report"):
                                        # Save selected alerts in session state
                                        st.session_state.selected_alerts = [row.to_dict() for i, row in filtered_df.iterrows() if st.session_state.get(f"alert_{i}", False)]
                                        if not st.session_state.selected_alerts:
                                            st.warning("No alerts selected for execution.")
                                        else:
                                            # Delete selected reports
                                            for row in st.session_state.selected_alerts:
                                                print(row["date"], row["company"], row["item"])
                                                db.delete_alert(row["date"], row["company"], row["item"])

                                            # Clear cached dataframe and rerun
                                            load_alerts.clear()
                                            # Reset checkbox selections
                                            for i in range(len(filtered_df)):
                                                st.session_state[f"alert_{i}"] = False
                                            st.success("Selected alerts deleted successfully")
                                            st.rerun()
                        else:
                            st.caption("Multiple report selection not allowed, please unselect all the alert and select only one to generate report")
                    else:
                        st.caption("Access Restricted - This page contains content that is available only to users with the config role. Please contact your system administrator if you believe you should have access.")
    with tab9:
        selected_alerts = []  # List to store selected alerts
        filtered_df = filter_df_mpa

        for i, row in filtered_df.iterrows():
            tags_html = "".join(f"<span class='tag'>{t}</span>" for t in row.get('tags', []))
            risk_html = "".join(f"<span class='risk-flag'>{r}</span>" for r in row.get('risk_flags', []))

            alert_container = st.container()
            with alert_container:
                if has_access("alert_score"):
                    st.markdown(f"""
                    <div class='alert-card'>
                        <div class='alert-header'>{row['company']} – <b>{row['item']}</b> <i>({row['item_class']})</i></div>
                        <div><b>Date:</b> {row['date']} | <b>Category:</b> {row['category']} | <b>Score:</b> {row['confidence_score']} | <b>Event(s):</b> {', '.join(row['event_type'])}</div>
                        <div style="margin-top: 0.5rem;color:#565656;"><b>Summary:</b> {row['summary']}
                        <a href="{row['url']}" target="_blank">{extract_domain(row['url'])}</a></div>
                        <div style="margin-top: 0.5rem;">{tags_html} {risk_html}</div>
                    </div>
                    """, unsafe_allow_html=True)
                else:
                    st.markdown(f"""
                    <div class='alert-card'>
                        <div class='alert-header'>{row['company']} – <b>{row['item']}</b> <i>({row['item_class']})</i></div>
                        <div><b>Date:</b> {row['date']} | <b>Category:</b> {row['category']} | <b>Event(s):</b> {', '.join(row['event_type'])}</div>
                        <div style="margin-top: 0.5rem;color:#565656;"><b>Summary:</b> {row['summary']}
                        <a href="{row['url']}" target="_blank">{extract_domain(row['url'])}</a></div>
                        <div style="margin-top: 0.5rem;">{tags_html} {risk_html}</div>
                    </div>
                    """, unsafe_allow_html=True)

                # Checkbox to select this alert
                checked = st.checkbox("Select this alert to generate report", key=f"alert_{i}")
                if checked:
                    selected_alerts.append(row)
                    if has_access("update_report"):
                        select_list = [row.to_dict() for i, row in filtered_df.iterrows() if st.session_state.get(f"alert_{i}", False)]
                        if len(select_list) == 1:
                            col_button, col_delete, col_blank  = st.columns([3.5, 3.1, 12])
                            with col_button:
                                if has_access("update_report"):
                                    if st.button("Execute Alert Summary", width="stretch", type="primary"):
                                        # Save selected alerts in session state
                                        st.session_state.selected_alerts = [row.to_dict() for i, row in filtered_df.iterrows() if st.session_state.get(f"alert_{i}", False)]
                                        if not st.session_state.selected_alerts:
                                            st.warning("No alerts selected for execution.")
                                        else:
                                            # Navigate to summary page
                                            logger.info("Alert has been selected for report generation", extra=st.session_state.log_extra)
                                            st.session_state.page = "alert_summary"
                                            st.rerun()
                            with col_delete:
                                if has_access("update_report"):
                                    if st.button("Delete Report"):
                                        # Save selected alerts in session state
                                        st.session_state.selected_alerts = [row.to_dict() for i, row in filtered_df.iterrows() if st.session_state.get(f"alert_{i}", False)]
                                        if not st.session_state.selected_alerts:
                                            st.warning("No alerts selected for execution.")
                                        else:
                                            # Delete selected reports
                                            for row in st.session_state.selected_alerts:
                                                print(row["date"], row["company"], row["item"])
                                                db.delete_alert(row["date"], row["company"], row["item"])

                                            # Clear cached dataframe and rerun
                                            load_alerts.clear()
                                            # Reset checkbox selections
                                            for i in range(len(filtered_df)):
                                                st.session_state[f"alert_{i}"] = False
                                            st.success("Selected alerts deleted successfully")
                                            st.rerun()
                        else:
                            st.caption("Multiple report selection not allowed, please unselect all the alert and select only one to generate report")
                    else:
                        st.caption("Access Restricted - This page contains content that is available only to users with the config role. Please contact your system administrator if you believe you should have access.")
    with tab10:
        selected_alerts = []  # List to store selected alerts
        filtered_df = filter_df_infarmed

        for i, row in filtered_df.iterrows():
            tags_html = "".join(f"<span class='tag'>{t}</span>" for t in row.get('tags', []))
            risk_html = "".join(f"<span class='risk-flag'>{r}</span>" for r in row.get('risk_flags', []))

            alert_container = st.container()
            with alert_container:
                if has_access("alert_score"):
                    st.markdown(f"""
                    <div class='alert-card'>
                        <div class='alert-header'>{row['company']} – <b>{row['item']}</b> <i>({row['item_class']})</i></div>
                        <div><b>Date:</b> {row['date']} | <b>Category:</b> {row['category']} | <b>Score:</b> {row['confidence_score']} | <b>Event(s):</b> {', '.join(row['event_type'])}</div>
                        <div style="margin-top: 0.5rem;color:#565656;"><b>Summary:</b> {row['summary']}
                        <a href="{row['url']}" target="_blank">{extract_domain(row['url'])}</a></div>
                        <div style="margin-top: 0.5rem;">{tags_html} {risk_html}</div>
                    </div>
                    """, unsafe_allow_html=True)
                else:
                    st.markdown(f"""
                    <div class='alert-card'>
                        <div class='alert-header'>{row['company']} – <b>{row['item']}</b> <i>({row['item_class']})</i></div>
                        <div><b>Date:</b> {row['date']} | <b>Category:</b> {row['category']} | <b>Event(s):</b> {', '.join(row['event_type'])}</div>
                        <div style="margin-top: 0.5rem;color:#565656;"><b>Summary:</b> {row['summary']}
                        <a href="{row['url']}" target="_blank">{extract_domain(row['url'])}</a></div>
                        <div style="margin-top: 0.5rem;">{tags_html} {risk_html}</div>
                    </div>
                    """, unsafe_allow_html=True)

                # Checkbox to select this alert
                checked = st.checkbox("Select this alert to generate report", key=f"alert_{i}")
                if checked:
                    selected_alerts.append(row)
                    if has_access("update_report"):
                        select_list = [row.to_dict() for i, row in filtered_df.iterrows() if st.session_state.get(f"alert_{i}", False)]
                        if len(select_list) == 1:
                            col_button, col_delete, col_blank  = st.columns([3.5, 3.1, 12])
                            with col_button:
                                if has_access("update_report"):
                                    if st.button("Execute Alert Summary", width="stretch", type="primary"):
                                        # Save selected alerts in session state
                                        st.session_state.selected_alerts = [row.to_dict() for i, row in filtered_df.iterrows() if st.session_state.get(f"alert_{i}", False)]
                                        if not st.session_state.selected_alerts:
                                            st.warning("No alerts selected for execution.")
                                        else:
                                            # Navigate to summary page
                                            logger.info("Alert has been selected for report generation", extra=st.session_state.log_extra)
                                            st.session_state.page = "alert_summary"
                                            st.rerun()
                            with col_delete:
                                if has_access("update_report"):
                                    if st.button("Delete Report"):
                                        # Save selected alerts in session state
                                        st.session_state.selected_alerts = [row.to_dict() for i, row in filtered_df.iterrows() if st.session_state.get(f"alert_{i}", False)]
                                        if not st.session_state.selected_alerts:
                                            st.warning("No alerts selected for execution.")
                                        else:
                                            # Delete selected reports
                                            for row in st.session_state.selected_alerts:
                                                print(row["date"], row["company"], row["item"])
                                                db.delete_alert(row["date"], row["company"], row["item"])

                                            # Clear cached dataframe and rerun
                                            load_alerts.clear()
                                            # Reset checkbox selections
                                            for i in range(len(filtered_df)):
                                                st.session_state[f"alert_{i}"] = False
                                            st.success("Selected alerts deleted successfully")
                                            st.rerun()
                        else:
                            st.caption("Multiple report selection not allowed, please unselect all the alert and select only one to generate report")
                    else:
                        st.caption("Access Restricted - This page contains content that is available only to users with the config role. Please contact your system administrator if you believe you should have access.")
    with tab11:
        selected_alerts = []  # List to store selected alerts
        filtered_df = filter_df_ansm

        for i, row in filtered_df.iterrows():
            tags_html = "".join(f"<span class='tag'>{t}</span>" for t in row.get('tags', []))
            risk_html = "".join(f"<span class='risk-flag'>{r}</span>" for r in row.get('risk_flags', []))

            alert_container = st.container()
            with alert_container:
                if has_access("alert_score"):
                    st.markdown(f"""
                    <div class='alert-card'>
                        <div class='alert-header'>{row['company']} – <b>{row['item']}</b> <i>({row['item_class']})</i></div>
                        <div><b>Date:</b> {row['date']} | <b>Category:</b> {row['category']} | <b>Score:</b> {row['confidence_score']} | <b>Event(s):</b> {', '.join(row['event_type'])}</div>
                        <div style="margin-top: 0.5rem;color:#565656;"><b>Summary:</b> {row['summary']}
                        <a href="{row['url']}" target="_blank">{extract_domain(row['url'])}</a></div>
                        <div style="margin-top: 0.5rem;">{tags_html} {risk_html}</div>
                    </div>
                    """, unsafe_allow_html=True)
                else:
                    st.markdown(f"""
                    <div class='alert-card'>
                        <div class='alert-header'>{row['company']} – <b>{row['item']}</b> <i>({row['item_class']})</i></div>
                        <div><b>Date:</b> {row['date']} | <b>Category:</b> {row['category']} | <b>Event(s):</b> {', '.join(row['event_type'])}</div>
                        <div style="margin-top: 0.5rem;color:#565656;"><b>Summary:</b> {row['summary']}
                        <a href="{row['url']}" target="_blank">{extract_domain(row['url'])}</a></div>
                        <div style="margin-top: 0.5rem;">{tags_html} {risk_html}</div>
                    </div>
                    """, unsafe_allow_html=True)

                # Checkbox to select this alert
                checked = st.checkbox("Select this alert to generate report", key=f"alert_{i}")
                if checked:
                    selected_alerts.append(row)
                    if has_access("update_report"):
                        select_list = [row.to_dict() for i, row in filtered_df.iterrows() if st.session_state.get(f"alert_{i}", False)]
                        if len(select_list) == 1:
                            col_button, col_delete, col_blank  = st.columns([3.5, 3.1, 12])
                            with col_button:
                                if has_access("update_report"):
                                    if st.button("Execute Alert Summary", width="stretch", type="primary"):
                                        # Save selected alerts in session state
                                        st.session_state.selected_alerts = [row.to_dict() for i, row in filtered_df.iterrows() if st.session_state.get(f"alert_{i}", False)]
                                        if not st.session_state.selected_alerts:
                                            st.warning("No alerts selected for execution.")
                                        else:
                                            # Navigate to summary page
                                            logger.info("Alert has been selected for report generation", extra=st.session_state.log_extra)
                                            st.session_state.page = "alert_summary"
                                            st.rerun()
                            with col_delete:
                                if has_access("update_report"):
                                    if st.button("Delete Report"):
                                        # Save selected alerts in session state
                                        st.session_state.selected_alerts = [row.to_dict() for i, row in filtered_df.iterrows() if st.session_state.get(f"alert_{i}", False)]
                                        if not st.session_state.selected_alerts:
                                            st.warning("No alerts selected for execution.")
                                        else:
                                            # Delete selected reports
                                            for row in st.session_state.selected_alerts:
                                                print(row["date"], row["company"], row["item"])
                                                db.delete_alert(row["date"], row["company"], row["item"])

                                            # Clear cached dataframe and rerun
                                            load_alerts.clear()
                                            # Reset checkbox selections
                                            for i in range(len(filtered_df)):
                                                st.session_state[f"alert_{i}"] = False
                                            st.success("Selected alerts deleted successfully")
                                            st.rerun()
                        else:
                            st.caption("Multiple report selection not allowed, please unselect all the alert and select only one to generate report")
                    else:
                        st.caption("Access Restricted - This page contains content that is available only to users with the config role. Please contact your system administrator if you believe you should have access.")

# -----------------------
# MAIN APP FLOW
# -----------------------
if "logged_in" not in st.session_state or not st.session_state.logged_in:
    logger.info("User prompted for authentication", extra=st.session_state.log_extra)
    render_header()
    login()
else:
    render_header()

    login_message(message="Executive Dashboard: CI Alerts")

    if st.session_state.get("page") not in ["alert_summary", "alert_report"]:
        logger.info("Loading user dashboard for display", extra=st.session_state.log_extra)
        show_dashboard()
    else:
        # --- Page flow for Alert Summary ---
        if st.session_state.get("page") == "alert_summary":
            st.markdown(
                f"""
                <h2 style="text-align:left; color:#2C3E50; font-size:16px; margin-bottom:5px;">
                    Execute Alert Summary
                </h2>
                """,
                unsafe_allow_html=True
            )
            # --- Buttons in same row, close to each other ---
            col1, col2, col3 = st.columns([0.7, 0.15, 0.15])  # small widths for buttons, rest for spacing
            
            with col1:
                st.write(f"**Selected {len(st.session_state.selected_alerts)} alert(s) for processing ...**")
            with col2:
                execute_clicked = st.button("Generate Report", key="execute_alert", type="primary")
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
                        <a href="{alert['url']}" target="_blank">{extract_domain(alert['url'])}</a></div>
                        <div style="margin-top: 0.5rem;">{tags_html} {risk_html}</div>
                    </div>
                    """, unsafe_allow_html=True)

            # --- New Fields ---
            #st.markdown("**📝 Review and Configure Report Generation Prompt**")
            system_prompt = get_prompt(name="generate_ci_report")
            st.markdown("")
            prompt_text = st.text_area("**Review and Configure Report Generation Prompt**",
                                        value=system_prompt.content,
                                        height=300,
                                        help="Edit the template below to guide how breaking news will be summarized into CI alerts")
            # --- Knowledge Base Checkboxes (default checked) ---
            ##st.write("**Configure Knowledge Base to enrich report**")
            st.markdown("")
            use_stored_kb = st.checkbox("Enrich with Stored Knowledge Base", value=True)
            use_custom_kb = st.checkbox("Enrich with Custom Knowledge Base", value=False)
            custom_kb = ""
            if use_custom_kb:
                custom_kb = st.text_area("**Insert custom knowledge information to enrich report **",
                                        value="",
                                        height=200)

            # Divider after checkboxes
            #st.divider()
            
            if execute_clicked:
                if has_access("generate_report"):
                    config = AlertSummaryConfig(
                        selected_alerts=st.session_state.selected_alerts,
                        prompt_text=prompt_text,
                        use_stored_kb=use_stored_kb,
                        use_custom_kb=use_custom_kb,
                        custom_kb = custom_kb,
                    )

                    # Store in session
                    st.session_state.alert_summary_config = config
                    st.success("Alert summary executed with provided configuration!")
                    

                    st.session_state.page = "alert_report"
                    # st.json(result)  # Debug/preview what’s stored

                    st.rerun()
                else:
                    st.warning("You do not have permission to generate report.")

            if back_clicked:
                st.session_state.page = None
                st.session_state.alert_summary_config = None
                st.session_state.selected_alerts = None
                st.rerun()

        if st.session_state.get("page") == "alert_report":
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

            logger.info("📝 Report creation in progress ...", extra=st.session_state.log_extra)
            pdf_path = None
            with st.status("Report creation in progress ...", expanded=True) as status:

                result = execute_ci_report_workflow(st.session_state.get("alert_summary_config"))
                
                # st.json(result)

                pdf_path = result.get("report_pdf_link")

                st.pdf(pdf_path)

                logger.info("Report creation completed", extra=st.session_state.log_extra)
                status.update(label="Report creation completed", state="complete")

            if pdf_path is not None:
                with open(pdf_path, "rb") as f:
                    st.download_button(
                        label=f"Download",
                        data=f,
                        file_name=os.path.basename(pdf_path),
                        mime="application/pdf",
                        icon=":material/download:",
                        on_click="ignore",
                        type="primary"
                    )
