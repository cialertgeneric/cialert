import streamlit as st
import pandas as pd
import os

import sys
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../../")))

from PIL import Image

from db.ci_report_store import get_reports, init_db
from util.ui_roles import has_access
from util.auth import login, login_message, render_header
from util.ci_logger import get_logger

# --- Initialize DB ---
init_db()
logger = get_logger(app_module="reports", app_logger="ci_ui_apps", log_file="logs/ci_ui_app.log")

st.set_page_config(page_title="SignaX by Inovis - CI Reports", page_icon=Image.open("assets/INOVIS-logo-alone-2025.png"), layout="wide", initial_sidebar_state="expanded")
render_header()

st.session_state.page = "ci_report"

if "opened_rows" not in st.session_state:
    st.session_state.opened_rows = set()

# Use session state to control when the dialog opens
if "open_dialog" not in st.session_state:
    st.session_state.open_dialog = False

def handle_dialog_dismiss():
    """Callback to reset the dialog state and perform cleanup."""
    st.session_state.open_dialog = False
    #st.rerun(scope="fragment")


@st.dialog("CI Report Viewer", width="large", dismissible=True, on_dismiss=handle_dialog_dismiss)
def pdf_view(link):
    st.session_state.open_dialog = True
    st.pdf(link)
    with open(pdf_path, "rb") as f:
        st.download_button(
            label=f"Download",
            data=f,
            file_name=os.path.basename(link),
            mime="application/pdf",
            icon=":material/download:",
            type="primary"
        )

# --- Sidebar Instructions ---

if "logged_in" not in st.session_state or not st.session_state.logged_in:
    logger.info("User prompted for authentication", extra=st.session_state.log_extra)
    login()
else:
    st.sidebar.markdown("""
            <h2 style="text-align:left; color:#2C3E50; font-size:18px; margin-bottom:10px;">
                How to View CI reports
            </h2>
            """,
            unsafe_allow_html=True)
    st.sidebar.markdown(
        """
        **Search**  
        - Use the search box to filter reports by **company name** or **item**.

        **Select Report to View**  
        - Check the box next to the reports you want to view. 

        **Unselect View**  
        - After viewing the pdf close the dialog and unselect the checkbox. 
        """,
            unsafe_allow_html=True
    )
    st.sidebar.markdown(
        """
        <hr style="margin:15px 0;">
        <p style="color:#7F8C8D; font-size:14px;">
            💡 <i>Tip: You can view only report at time</i>
        </p>
        """,
        unsafe_allow_html=True
    )

    login_message(message="CI Reports")

    # --- Fetch reports ---
    reports = get_reports()

    if not reports:
        st.warning("No reports available yet.", icon="⚠️")
    else:
        df = pd.DataFrame([r.model_dump() for r in reports])
        df = df.reset_index(drop=True)

        # --- Search ---
        search_term = st.text_input("Search Reports", placeholder="Enter company or item...")
        if search_term:
            df = df[df.apply(lambda row: search_term.lower() in row.astype(str).str.lower().to_string(), axis=1)]

        # --- Prepare dataframe for display ---
        df_display = df.copy()
        df_display["Download"] = df_display["report_pdf_link"].apply(
            lambda path: "Available" if os.path.exists(path) else "Missing"
        )
        df_display["Select"] = False  # checkbox column
        # logger.info(f"df_display : {df_display}")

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
            width="stretch",
        )

        # logger.info(f"edited_df : {edited_df}")

        # --- Download button(s) above the table ---
        selected_rows = edited_df[edited_df["Select"] == True]

        with download_container:
            if not selected_rows.empty:
                # Iterate over selected rows
                for idx, row in selected_rows.iterrows():
                    # Skip if already opened
                    if idx in st.session_state.opened_rows:
                        continue

                    pdf_path = row["report_pdf_link"]

                    if not os.path.exists(pdf_path):
                        st.warning(f"File not found: {pdf_path}")
                        # Deselect the row even if the file is missing
                        edited_df.loc[idx, "Select"] = False
                        continue

                    # Only open one PDF at a time
                    if not st.session_state.get("open_dialog", False):
                        try:
                            with open(pdf_path, "rb") as f:
                                logger.info(f"Downloading document {pdf_path}", extra=st.session_state.get("log_extra", {}))
                                # logger.info(f"DF - before {edited_df}")
                                #edited_df.loc[idx, "Select"] = False  # reset selection
                                # logger.info(f"DF - After {edited_df}")
                                
                                st.session_state.open_dialog = True
                                st.session_state.opened_rows.add(idx)
                                pdf_view(pdf_path)  # your function to display PDF
                        finally:
                            st.session_state.open_dialog = False
                        break  # exit after opening one PDF

        selected_rows = edited_df[edited_df["Select"] == False]
        if not selected_rows.empty:
            # Iterate over selected rows
            for idx, row in selected_rows.iterrows():
                if idx in st.session_state.opened_rows:
                    st.session_state.opened_rows.remove(idx)

                            

