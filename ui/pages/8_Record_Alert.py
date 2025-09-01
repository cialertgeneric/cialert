import sys
import os
from datetime import datetime

# Add project root to sys.path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../../")))

import streamlit as st
from db.ci_alert_db import CIAlertDB
from util.ui_roles import has_access
from util.auth import login, login_message, render_header
from util.ci_logger import get_logger

# --- Page setup ---
st.set_page_config(
    page_title="CI Alert Manager", 
    page_icon="🅲🅸", 
    layout="wide", 
    initial_sidebar_state="expanded"
)
render_header()

st.session_state.page = "ci_alert"

db = CIAlertDB()
logger = get_logger(
    app_module="alert management", 
    app_logger="ci_ui_apps", 
    log_file="logs/ci_ui_app.log"
)

# --- Session state defaults ---
if "edit_alert" not in st.session_state:
    st.session_state.edit_alert = None
if "flash" not in st.session_state:
    st.session_state.flash = ""

def clear_form():
    st.session_state.edit_alert = None
    st.session_state.flash = ""
    st.rerun(scope="app")

if "logged_in" not in st.session_state or not st.session_state.logged_in:
    logger.info("User prompted for authentication", extra=st.session_state.log_extra)
    login()
else:
    login_message(message="📢 CI Alert Management")

    # --- Selection field for input method ---
    st.markdown(
        "<h4 style='font-size:16px; color:#2C3E50; margin-bottom:-70px;'>Select method to add CI Alert</h4>", 
        unsafe_allow_html=True
    )

    method = st.selectbox(
        "",  # leave label empty since we styled it manually
        ["Add CI Alert manually", "Add CI Alert using link", "Add CI Alert using prompt"]
    )

    # --- Conditional UI rendering ---
    if method == "Add CI Alert manually":

        # --- Alert Form in Main Area ---
        st.markdown(
            """
            <h2 style="text-align:left; color:#2C3E50; font-size:16px; margin-bottom:-200px;">
                ➕ Add CI Alert manually
            </h2>
            """,
            unsafe_allow_html=True
        )
        st.markdown("---")
        
        # Default values
        default_values = {
            "date": datetime.today().strftime("%Y-%m-%d"),
            "company": "",
            "item": "",
            "item_class": "",
            "category": "",
            "event_type": "",
            "confidence_score": 5.0,
            "summary": "",
            "source": "",
            "version": 1,
            "tags": "",
            "risk_flags": "",
            "is_critical": False,
            "url": ""
        }

        # Pre-fill if editing
        if st.session_state.edit_alert:
            alert_data = db.get_alert_list(
                st.session_state.edit_alert["date"],
                st.session_state.edit_alert["company"],
                st.session_state.edit_alert["item"]
            )
            if alert_data:
                default_values.update(alert_data[0])

        with st.form("alert_form", border=False, clear_on_submit=False):
            col1, col2 = st.columns(2)
            with col1:
                input_date = st.date_input(
                    "Date", 
                    datetime.strptime(default_values["date"], "%Y-%m-%d")
                )
                company = st.text_input("Company", default_values["company"])
                item = st.text_input("Item", default_values["item"])
                item_class = st.text_input("Item Class", default_values["item_class"])
                category = st.text_input("Category", default_values["category"])
                event_type = st.text_input("Event Type (comma-separated)", default_values["event_type"])
            with col2:
                confidence_score = st.slider(
                    "Confidence Score", 0.0, 10.0, float(default_values["confidence_score"]), 0.1
                )
                source = st.text_input("Source", default_values["source"])
                version = st.number_input("Version", 1, 100, int(default_values["version"]))
                tags = st.text_input("Tags (comma-separated)", default_values["tags"] or "")
                url = st.text_input("URL", default_values["url"])
                risk_flags = st.text_input("Risk Flags (comma-separated)", default_values["risk_flags"] or "")

            summary = st.text_area("Summary", default_values["summary"], height=160)
            is_critical = st.checkbox("Critical Alert?", default_values["is_critical"])
            st.markdown("")

            col1, col2 = st.columns([11, 1.2])
            with col1:
                submitted = st.form_submit_button("Save Alert")
                if submitted:
                    # Validate all fields
                    required_fields = [
                        company, item, item_class, category, event_type, summary, source, url
                    ]
                    if any(not f or (isinstance(f, list) and len(f) == 0) for f in required_fields):
                        st.error("All fields must be filled in.")
                    else:
                        # Format date to "Month DD, YYYY"
                        formatted_date = input_date.strftime("%B %d, %Y")

                        alert = {
                            "date": formatted_date,
                            "company": company.strip(),
                            "item": item.strip(),
                            "item_class": item_class.strip(),
                            "category": category.strip(),
                            "event_type": [e.strip() for e in event_type.split(",") if e.strip()],
                            "confidence_score": confidence_score,
                            "summary": summary.strip(),
                            "source": source.strip(),
                            "version": version,
                            "tags": [t.strip() for t in tags.split(",") if t.strip()],
                            "risk_flags": [r.strip() for r in risk_flags.split(",") if r.strip()],
                            "is_critical": is_critical,
                            "url": url.strip()
                        }
                        try:
                            db.insert_alert(alert)
                            st.session_state.flash = f"✅ Alert saved for {company} - {item}"
                            logger.info(f"Saved CI Alert for {company}-{item}", extra=st.session_state.log_extra)
                            st.text_input("Company", defaults["company"], key="company")
                            clear_form()
                        except Exception as e:
                            st.error(f"Failed to save alert: {e}")

                with col2:
                    if st.form_submit_button("Clear Form"):
                        clear_form()
    # -------------------------
    # Add CI Alert using link
    # -------------------------
    elif method == "Add CI Alert using link":
        st.markdown(
            """
            <h2 style="text-align:left; color:#2C3E50; font-size:16px; margin-bottom:5px;">
                🌐 Add CI Alert from Link
            </h2>
            """,
            unsafe_allow_html=True
        )
        with st.form("link_form", border=False, clear_on_submit=False):
            url_input = st.text_input("Enter article URL")
            submitted_link = st.form_submit_button("Generate Alert")
            if submitted_link:
                if not url_input.strip():
                    st.error("Please provide a valid URL.")
                else:
                    st.success(f"🔗 The feature implementation in progress, please wait for few days ...")

    # -------------------------
    # Add CI Alert using prompt
    # -------------------------
    elif method == "Add CI Alert using prompt":
        st.markdown(
            """
            <h2 style="text-align:left; color:#2C3E50; font-size:16px; margin-bottom:5px;">
                ✍️ Add CI Alert from Prompt
            </h2>
            """,
            unsafe_allow_html=True
        )
        with st.form("prompt_form", border=False, clear_on_submit=False):
            prompt_text = st.text_area("Enter your prompt for alert creation", height=160)
            submitted_prompt = st.form_submit_button("Generate Alert")
            if submitted_prompt:
                if not prompt_text.strip():
                    st.error("Please provide a prompt.")
                else:
                    st.success(f"📝 The feature implementation in progress, please wait for few days ...")

    # --- Flash message ---
    if st.session_state.flash:
        st.success(st.session_state.flash)
        st.session_state.flash = ""
