# utils/auth.py
import streamlit as st
from datetime import datetime, date

import os,sys
# Add project root to sys.path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../")))

from util.ui_roles import set_user_role
from util.ci_logger import set_logger_user

# --- Define users and roles ---
USER_CREDENTIALS = {
    "admin": {"password": "mglNZA^0#uy+", "role": "admin"},
    "executive": {"password": "tohAVf>0)Q/i", "role": "executive"},
    "config": {"password": "L'rJYNhGi(G|", "role": "config"},
    "viewer": {"password": "3hiT(R?TW=lG", "role": "view"},
}


def login(margin=20):
    """
    Display login form and store login state in st.session_state.
    """
    st.set_page_config(
        page_title="Executive CI Alerts", 
        page_icon="🅲🅸", 
        layout="wide", 
        initial_sidebar_state="expanded"
    )
    st.markdown(
        f"""
        <h2 style="text-align:left; color:#2C3E50; font-size:18px; margin-top:{margin}px;margin-bottom:10px;">
            🔐 Executive CI Alerts Login
        </h2>
        """,
        unsafe_allow_html=True
    )

    if "logged_in" not in st.session_state:
        st.session_state.logged_in = False
        st.session_state.username = None
        st.session_state.role = None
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
            set_user_role(st.session_state.role)
            st.session_state.login_error = False
            st.success(f"Logged in as **{username}** ({st.session_state.role})")
            set_logger_user(username)
            st.rerun()
        else:
            st.session_state.login_error = True

    if st.session_state.login_error:
        st.error("Invalid username or password. Please check your credentials and try again.")


def login_message(message):
    """
    Adds a logout button in the sidebar and clears session state.
    """
    # --- Title ---
    st.markdown(
            """
            <div style="margin-top:10px;">
            </div>
            """,
            unsafe_allow_html=True
        )
    col1, col2 = st.columns([8, 1])  # Adjust ratios as needed
    
    with col1:
        st.markdown(
            f"""
            <h2 style="text-align:left; color:#2C3E50; font-size:18px; margin-bottom:5px;">
                {message}
            </h2>
            """,
            unsafe_allow_html=True
        )

    with col2:
        if st.button("Logout"):
            st.session_state.clear()
            st.rerun()

    st.caption(f"Last updated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} | Logged in as **{st.session_state.username}** ({st.session_state.role})")

def render_header():
    st.markdown(
        """
        <div style="border-bottom:2px solid #2C3E50; padding-bottom:0px; margin-bottom:0px;">
            <h2 style="color:#2C3E50; margin-top:-30px; margin-bottom:-10px; font-size:22px;">
                🅲🅸 Competitive Intelligence System Portal
            </h2>
        </div>
        """,
        unsafe_allow_html=True
    )
