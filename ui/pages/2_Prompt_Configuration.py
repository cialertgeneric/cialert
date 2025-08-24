import sys
import os

# Add project root to sys.path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../../")))

import streamlit as st
from db.prompt_db import (
    init_db, add_prompt, get_prompts, get_prompt,
    update_prompt, delete_prompt, prompt_exists
)

# --- Constants ---
NODE_OPTIONS = ["summarize_news_article", "refine_ci_report", "generate_ci_report"]

# --- Page setup ---
st.set_page_config(page_title="Prompt Editor", page_icon="🅲🅸", layout="wide", initial_sidebar_state="expanded")
st.markdown(
    """
    <style>
        /* Hide the sidebar collapse/expand control (with !important) */
        [data-testid="collapsedControl"] {
            display: none !important; #
        }
        /* Hide Streamlit menu, footer, and toolbar */
        #MainMenu {visibility: hidden;}  /* */
        footer {visibility: hidden;} /* */


        /* Hide the deploy button (appears when running locally) */
        .stDeployButton {display: none;} /* */

        /* Remove top padding and margin from main content - using more general selectors */
        .block-container {
            padding-top: 0rem; /* */
            padding-bottom: 0rem;
            margin-top: 0rem;  /* */
            margin-bottom: 0rem;
        }

    </style>
    """,
    unsafe_allow_html=True
)

# st.markdown(
#     """
#         <div style="text-align:center; margin-top:40px">
#     """)

# st.markdown(
#     """
#     <div style="text-align:center; margin-top:40px;margin-bottom:20px;">
#         <img src="https://inovis.global/images/INOVISlogo-white-overlay.png" 
#              alt="Company Logo" width="120"><p>Competitive Intelligence System</p>
#     </div>
#     <hr class="logo-divider" style="margin-top:-20px;margin-bottom:-5px;">
#     """,
#     unsafe_allow_html=True
# )

st.session_state.page = "ci_prompt"

init_db()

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

# --- Sidebar form ---
with st.sidebar:
    #st.title("Prompt Editor")
    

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
            if st.button("Update"):
                if not content.strip():
                    st.warning("Prompt content cannot be empty.")
                else:
                    if update_prompt(st.session_state.edit_node, content):
                        st.session_state.flash = f"Prompt '{st.session_state.edit_node}' updated."
                    else:
                        st.session_state.flash = "Update failed."
                    clear_form()
        else:
            if st.button("Add Prompt"):
                if not content.strip():
                    st.warning("Prompt content cannot be empty.")
                elif prompt_exists(node):
                    st.error(f"A prompt with node '{node}' already exists.")
                else:
                    try:
                        add_prompt(node, content)
                        st.session_state.flash = f"Added prompt for node '{node}'."
                        clear_form()
                    except Exception as e:
                        st.error(f"Failed to add prompt: {e}")

    with col2:
        if st.button("Clear"):
            clear_form()

# --- Main display ---
st.markdown(
        """
        <h2 style="text-align:left; color:#2C3E50; font-size:18px; margin-top:40px;margin-bottom:10px;">
            🚨 Prompt Editor
        </h2>
        """,
        unsafe_allow_html=True
    )

if st.session_state.flash:
    st.success(st.session_state.flash)
    st.session_state.flash = ""

prompts = get_prompts().prompts

if not prompts:
    st.info("No prompts yet — add one from the sidebar.")
else:
    for p in prompts:
        cols = st.columns([2.5, 9.5, 0.8, 1.2])
        cols[0].write(f"**{p.name}**")
        cols[1].markdown(f"```{p.content[:2000] + ('...' if len(p.content) > 2000 else '')}```")
        if cols[2].button("Edit", key=f"edit_{p.name}"):
            st.session_state.edit_node = p.name
            st.rerun()
        if cols[3].button("Delete", key=f"del_{p.name}"):
            delete_prompt(p.name)
            st.session_state.flash = f"Deleted prompt '{p.name}'."
            st.rerun()

st.markdown("---")

