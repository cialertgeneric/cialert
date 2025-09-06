# utils/auth.py
import streamlit as st
from datetime import datetime, date

from PIL import Image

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


def login(margin=-20):
    """
    Display login form and store login state in st.session_state.
    """
    st.set_page_config(
        page_title="SignaX by Inovis - Portal Login", 
        page_icon=Image.open("assets/INOVIS-logo-alone-2025.png"),
        layout="wide", 
        initial_sidebar_state="expanded"
    )
    st.markdown(
        f"""
        <h2 style="text-align:left; color:#2C3E50; font-size:18px; margin-top:{margin}px;margin-bottom:10px;">
            Login to SignaX Portal
        </h2>
        """,
        unsafe_allow_html=True
    )

    # Inject CSS for sidebar background
    st.markdown(
        """
        <style>
            /* Sidebar background */
            section[data-testid="stSidebar"] {
                background-color: #ecf0ee !important;
            }
        </style>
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
    login_btn = st.button("Login", type="primary")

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
    
    # Inject CSS for sidebar background
    st.markdown(
        """
        <style>
            /* Sidebar background */
            section[data-testid="stSidebar"] {
                background-color: #ecf0ee !important;
                font-family: Aptos;
                font-weight: 600;
            }
        </style>
        """,
        unsafe_allow_html=True
    )
    st.markdown(
        """
        <style>
        /* Robust sidebar active menu highlight */
        [data-testid="stSidebarNav"] [aria-current="page"] {
            background-color: #d0d9d6 !important;
            border-radius: 8px;
            padding-left: 8px;
            padding-right: 8px;
        }

        /* Optional: change font color of active menu item */
        [data-testid="stSidebarNav"] [aria-current="page"] * {
            color: #2C3E50 !important;
        }
        </style>
        """,
        unsafe_allow_html=True
    )

    st.markdown(
        """
        <style>
        div.stButton > button {
            white-space: nowrap;     /* prevent text wrapping */
            overflow: hidden;        /* hide overflow if too long */
            text-overflow: ellipsis; /* add "..." if it overflows */
        }
        </style>
        """,
        unsafe_allow_html=True
    )
    col1, col2 = st.columns([8, 1])  # Adjust ratios as needed
    
    with col1:
        st.markdown(
            f"""
            <h2 style="text-align:left; color:#2C3E50; font-size:18px; margin-top:-40px; margin-bottom:-100px;">
                {message}
            </h2>
            """,
            unsafe_allow_html=True
        )
        st.caption(f"Last updated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} | Logged in as **{st.session_state.username}** ({st.session_state.role})")

    with col2:
        if st.button("Logout"):
            st.session_state.clear()
            st.rerun()

    
def render_header():
    logo_path = os.path.join("assets", "logo-2025-SignaX-INOVIS.svg")  # adjust path

    if os.path.exists(logo_path):
        # Create a div-like layout with border
        st.image(logo_path, width=140)  # adjust width as needed
        st.markdown(
            """
            <div style="border-bottom:1px solid #2C3E50; padding-bottom:-60px; margin-top:-15px;margin-bottom:-400px;">
            </div>
            """,
            unsafe_allow_html=True
        )
    else:
        st.warning(f"Logo not found: {logo_path}")
