import streamlit as st
import pandas as pd
import os

import sys
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../../")))
from db.ci_report_store import get_reports, init_db
from util.ui_roles import has_access
from util.auth import login, login_message, render_header
from util.ci_logger import get_logger

# --- Initialize DB ---
init_db()
logger = get_logger(app_module="reports", app_logger="ci_ui_apps", log_file="logs/ci_ui_app.log")

st.set_page_config(page_title="Executive CI Reports", page_icon="🅲🅸", layout="wide", initial_sidebar_state="expanded")
render_header()

st.session_state.page = "ci_report"

# --- Sidebar Instructions ---

if "logged_in" not in st.session_state or not st.session_state.logged_in:
    logger.info("User prompted for authentication", extra=st.session_state.log_extra)
    login()
else:
    st.sidebar.markdown("""
            <h2 style="text-align:left; color:#2C3E50; font-size:18px; margin-bottom:10px;">
                How to Download CI reports
            </h2>
            """,
            unsafe_allow_html=True)
    st.sidebar.markdown(
        """
        **Search**  
        - Use the search box to filter reports by **company name** or **item**.

        **Select Reports**  
        - Check the box next to the reports you want to download. 

        **Download**  
        - Use the download button(s) above the table to get the PDF files. 
        """,
            unsafe_allow_html=True
    )
    st.sidebar.markdown(
        """
        <hr style="margin:15px 0;">
        <p style="color:#7F8C8D; font-size:14px;">
            💡 <i>Tip: You can select multiple reports and download them individually.</i>
        </p>
        """,
        unsafe_allow_html=True
    )

    login_message(message="Executive Competitive Intelligence Reports")

    # --- Fetch reports ---
    reports = get_reports()

    if not reports:
        st.warning("⚠️ No reports available yet.", icon="⚠️")
    else:
        df = pd.DataFrame([r.model_dump() for r in reports])
        df = df.reset_index(drop=True)

        # --- Search ---
        st.markdown("""
            <h2 style="text-align:left; color:#2C3E50; font-size:16px; margin-bottom:-100px;">
                Search Reports
            </h2>
            """,
            unsafe_allow_html=True)
        search_term = st.text_input("", placeholder="Enter company or item...")
        if search_term:
            df = df[df.apply(lambda row: search_term.lower() in row.astype(str).str.lower().to_string(), axis=1)]

        # --- Prepare dataframe for display ---
        df_display = df.copy()
        df_display["Download"] = df_display["report_pdf_link"].apply(
            lambda path: "Available" if os.path.exists(path) else "Missing"
        )
        df_display["Select"] = False  # checkbox column

        # --- Place download button container ---
        download_container = st.container()

        # --- Editable dataframe with checkboxes ---
        edited_df = st.data_editor(
            df_display,
            column_config={
                "Select": st.column_config.CheckboxColumn("Select", help="Select reports to download"),
                "company": "Company",
                "item": "Item",
                "item_class": "Item Class",
                "generated_time": "Generated Time",
                "Download": "Report Availability",
            },
            hide_index=True,
            use_container_width=True,
        )

        # --- Download button(s) above the table ---
        selected_rows = edited_df[edited_df["Select"] == True]
        with download_container:
            if not selected_rows.empty:
                for idx, row in selected_rows.iterrows():
                    pdf_path = row["report_pdf_link"]
                    if os.path.exists(pdf_path):
                        with open(pdf_path, "rb") as f:
                            logger.info(f"Downloaidng document {pdf_path}", extra=st.session_state.log_extra)
                            st.download_button(
                                label=f"Download {os.path.basename(pdf_path)}",
                                data=f,
                                file_name=os.path.basename(pdf_path),
                                mime="application/pdf",
                                key=f"download_{idx}"
                            )

