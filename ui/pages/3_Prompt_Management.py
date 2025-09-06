import sys
import os

# Add project root to sys.path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../../")))

from PIL import Image

import streamlit as st
from db.prompt_db import (
    init_db, add_prompt, get_prompts, get_prompt,
    update_prompt, delete_prompt, prompt_exists
)
from util.ui_roles import has_access
from util.auth import login, login_message, render_header
from util.ci_logger import get_logger

# --- Constants ---
NODE_OPTIONS = ["summarize_news_article", "refine_ci_report", "generate_ci_report", "search_ci_news"]

# --- Page setup ---
st.set_page_config(page_title="SignaX by Inovis - Prompt Configuration", page_icon=Image.open("assets/INOVIS-logo-alone-2025.png"), layout="wide", initial_sidebar_state="expanded")
render_header()

st.session_state.page = "ci_prompt"

init_db()
logger = get_logger(app_module="prompt management", app_logger="ci_ui_apps", log_file="logs/ci_ui_app.log")

# --- Session state defaults ---
if "edit_node" not in st.session_state:
    st.session_state.edit_node = None
if "flash" not in st.session_state:
    st.session_state.flash = ""
if "node" not in st.session_state:
    st.session_state.node = NODE_OPTIONS[0]
if "content1" not in st.session_state:
    st.session_state.content1 = ""

def clear_form():
    st.session_state.edit_node = None
    st.session_state.flash = ""
    #st.session_state.node = NODE_OPTIONS[0]
    st.session_state.content1 = ""
    st.rerun()

if "logged_in" not in st.session_state or not st.session_state.logged_in:
    #render_header()
    logger.info("User prompted for authentication", extra=st.session_state.log_extra)
    login()
else:
    # --- Sidebar form ---
    with st.sidebar:
        #st.title("Prompt Editor")
        
        # Check role for adding/updating prompts
        if has_access("config_prompt"):
            # If editing, pre-fill form values (but don't overwrite session keys directly)
            default_node = st.session_state.node
            default_content = st.session_state.content1

            if st.session_state.edit_node:
                prompt_data = get_prompt(st.session_state.edit_node)
                if prompt_data:
                    default_node = prompt_data.name
                    default_content = prompt_data.content

            node = st.selectbox(
                "Prompt Node",
                NODE_OPTIONS,
                index=NODE_OPTIONS.index(default_node),
                key="node"
            )
            content = st.text_area(
                "Prompt Content",
                height=400,
                value=default_content,
                key="content"
            )

            col1, col2 = st.columns(2)
            with col1:
                if st.session_state.edit_node:
                    if st.button("Update", type="primary"):
                        if not content.strip():
                            st.warning("Prompt content cannot be empty.")
                        else:
                            if update_prompt(st.session_state.edit_node, content):
                                st.session_state.flash = f"Prompt '{st.session_state.edit_node}' updated."
                                logger.info(f"Updated prompt for node {st.session_state.edit_node}", extra=st.session_state.log_extra)
                            else:
                                st.session_state.flash = "Update failed."
                            clear_form()
                else:
                    if st.button("Add Prompt", type="primary"):
                        if not content.strip():
                            st.warning("Prompt content cannot be empty.")
                        elif prompt_exists(node):
                            st.error(f"A prompt with node '{node}' already exists.")
                        else:
                            try:
                                add_prompt(node, content)
                                st.session_state.flash = f"Added prompt for node '{node}'."
                                logger.info(f"Added prompt for node {node}", extra=st.session_state.log_extra)
                                clear_form()
                            except Exception as e:
                                st.error(f"Failed to add prompt: {e}")

            with col2:
                if st.button("Clear"):
                    clear_form()

    # --- Main display ---
    login_message(message="Prompt Management")

    if st.session_state.flash:
        st.success(st.session_state.flash)
        st.session_state.flash = ""

    if has_access("config_prompt"):
        prompts = get_prompts().prompts

        if not prompts:
            st.info("No prompts yet — add one from the sidebar.")
        else:
            for p in prompts:
                cols = st.columns([2.5, 9.5, 0.8, 1.2])
                cols[0].write(f"**{p.name}**")
                cols[1].markdown(f"```{p.content[:2000] + ('...' if len(p.content) > 2000 else '')}```")
                
                if cols[2].button("Edit", key=f"edit_{p.name}", type="primary"):
                    st.session_state.edit_node = p.name
                    st.rerun()
                if cols[3].button("Delete", key=f"del_{p.name}"):
                    delete_prompt(p.name)
                    st.session_state.flash = f"Deleted prompt '{p.name}'."
                    st.rerun()

        st.markdown("---")
    else:
        st.warning("""
            Access Restricted - This page contains content that is available only to users with the Admin role. Please contact your system administrator if you believe you should have access.
        """)

