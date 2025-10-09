import streamlit as st
import os, sys

from PIL import Image

# Add project root to sys.path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../")))

from util.auth import login, login_message, render_header
from util.ui_roles import has_access
from util.ci_logger import get_logger

logger = get_logger(
    app_module="home",
    app_logger="ci_ui_apps",
    log_file="logs/ci_ui_app.log"
)

# --- Streamlit Page Config ---
st.set_page_config(
    page_title="SignaX by INOVIS",
    page_icon=Image.open("assets/INOVIS-logo-alone-2025.png"),
    layout="wide",
    initial_sidebar_state="expanded"
)

def logout():
    """Clear login state and rerun the app."""
    st.session_state.logged_in = False
    st.session_state.show_sidebar = False
    st.rerun()

def render_logout_button():
    """Show logout button in sidebar (or header)."""
    if st.sidebar.button("Logout", type="primary"):
        logout()

def create_setup_list():
    setup_list = []
    setup_list.append(st.Page("pages/2_Competitive_Configuration_Manager.py", title="Configuration", icon=":material/tune:"))
    if has_access("config_prompt"):
        setup_list.append(st.Page("pages/3_Prompt_Management.py", title="Prompt", icon=":material/call_to_action:"))
    setup_list.append(st.Page("pages/7_Service_Logs.py", title="Log View", icon=":material/monitoring:"))
    setup_list.append(st.Page("pages/5_Competitive_Knowledge_Base.py", title="Knowledge Base", icon=":material/library_books:"))

    return setup_list

# --- Login handling ---
if "logged_in" not in st.session_state:
    st.session_state.logged_in = False

if not st.session_state.logged_in:
    logger.info("User prompted for authentication", extra=st.session_state.get("log_extra", {}))
    # --- Render Header ---
    render_header()
    st.markdown(
        """
        <style>
        [data-testid="stSidebar"] {display: none;}
        </style>
        """,
        unsafe_allow_html=True
    )

    login()
else:
    # --- Sidebar Logo ---
    st.logo(
        image="assets/INOVIS-logo-alone-2025.svg",  # shown in sidebar
        link="https://cialert.aiagentasservice.com",
        size="large"
    )

    #render_logout_button()

    # --- Optional login message ---
    #login_message(message="Welcome to CI Alert System")

    # --- Navigation Pages ---

    pg = st.navigation({
        "Insights": [
            st.Page("pages/1_Competitive_Intellegence_Dashboard.py", title="Dashboard", icon=":material/home:"),
            st.Page("pages/4_Competitive_intelligence_Report.py", title="Reports", icon=":material/picture_as_pdf:"),
            st.Page("pages/9_Conversational_AI.py", title="Regualatory AI", icon=":material/mark_unread_chat_alt:"),
            st.Page("pages/8_Record_Alert.py", title="Add News Alert", icon=":material/notification_add:"),
            st.Page("pages/6_Competitive_Intelligence_Usage.py", title="Help", icon=":material/help:")
        ],
        "SignaX Setup": create_setup_list()
    })

    # --- Run selected page ---
    pg.run()
