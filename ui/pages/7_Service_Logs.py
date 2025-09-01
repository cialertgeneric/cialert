import streamlit as st
from pathlib import Path
from collections import deque

import sys
import os

# Add project root to sys.path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../../")))

from util.ui_roles import has_access
from util.auth import login, login_message, render_header
from util.ci_logger import get_logger

logger = get_logger(app_module="app logs", app_logger="ci_ui_apps", log_file="logs/ci_ui_app.log")

# -----------------------------
# Function to read last N lines
# -----------------------------
def read_last_lines(file_path, n=500):
    log_file = Path(file_path)
    if not log_file.exists():
        st.error(f"Log file does not exist: {log_file}")
        return []

    with open(log_file, "r") as f:
        # Keep only the last n lines
        return list(deque(f, maxlen=n))

# -----------------------------
# Main Streamlit app
# -----------------------------
st.set_page_config(page_title="Log Viewer", layout="wide", initial_sidebar_state="expanded")
render_header()

if "logged_in" not in st.session_state or not st.session_state.logged_in:
    logger.info("User prompted for authentication", extra=st.session_state.log_extra)
    login()
else:
    # --- Main display ---
    login_message(message="Log Viewer")

    if not has_access("config_prompt"):
            st.warning("You do not have permission to manage prompts.")
    else:
        # -----------------------------
        # Log file selection
        # -----------------------------
        log_files = ["logs/ci_ui_app.log"]
        st.markdown(
            f"""
            <h2 style="text-align:left; color:#2C3E50; font-size:16px; margin-bottom:-100px;">
                Select log file
            </h2>
            """,
            unsafe_allow_html=True
        )
        selected_log = st.selectbox("", options=log_files)
        refresh = st.button("Refresh Logs")

        logger.info(f"Loading log messages from file - {selected_log}", extra=st.session_state.log_extra)

        last_lines = read_last_lines(selected_log, n=500)
            
        if last_lines:
            st.markdown(
                f"""
                <div style="border-bottom:1px solid #2C3E50; padding-bottom:0px; margin-bottom:0px;">
                <h2 style="text-align:left; color:#2C3E50; font-size:16px; margin-bottom:-10px;">
                    Displaying last 500 lines from: {selected_log}
                </h2></div>
                """,
                unsafe_allow_html=True
            )
            st.code("".join(last_lines[::-1]), language="text", line_numbers=True)

        if refresh:
            st.rerun()


