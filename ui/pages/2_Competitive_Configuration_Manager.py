import os
import sys
import math
import uuid

from PIL import Image

# Add project root to sys.path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../../")))

import streamlit as st
from model.ci_workflow_state import AlertRequest
from db.ci_alert_config import init_config_table, load_config, add_config, update_config, delete_config, delete_other_change_ids
from util.ui_roles import has_access

from util.auth import login, login_message, render_header
from util.ci_logger import get_logger

# Check access for editing
can_edit = has_access("config_manager")

st.set_page_config(page_title="SignaX by Inovis - Configuration", menu_items={}, page_icon=Image.open("assets/INOVIS-logo-alone-2025.png"), layout="wide", initial_sidebar_state="expanded")
logger = get_logger(app_module="configuration manager", app_logger="ci_ui_apps", log_file="logs/ci_ui_app.log")

render_header()

def is_number_parse(s):
    try:
        int(s)  
        return True
    except ValueError:
        return False

if "logged_in" not in st.session_state or not st.session_state.logged_in:
    logger.info("User prompted for authentication", extra=st.session_state.log_extra)
    login()
else:

    st.session_state.page = "ci_config"
    
    login_message(message="Competitive Intelligence Alert Configuration")

    init_config_table()

    df = load_config()

    # -------------------------------
    # Search Filter
    # -------------------------------
    search = st.text_input("Search Configuration", placeholder="Search by any field...")
    filtered_df = df[
        df.apply(lambda row: search.lower() in " ".join([str(v) for v in row.values]).lower(), axis=1)
    ] if search else df

    # -------------------------------
    # Editable DataFrame
    # -------------------------------
    st.markdown(
            """
            <h2 style="text-align:left; color:#2C3E50; font-size:18px; margin-bottom:10px;">
                CI Alert Configurations
            </h2>
            """,
            unsafe_allow_html=True
        )

    with st.sidebar:
        if can_edit:
            st.markdown("## Help")
            st.markdown(
                """
                **Adding an Entry**  
                - Fill in required fields in the input form.  
                - Click **Save / Add Alert** to insert into the database.  

                **Updating an Entry**  
                - Use the **editable table** to modify existing values.  
                - Changes are saved automatically or via an **Update** button.  

                **Deleting an Entry**  
                - Use the **Delete** button/icon next to a row.  
                - Entry will be permanently removed from the database.  
                """
            )

    if True:
        st.markdown(
            """
            <style>
            /* Target the data editor cells */
            .st-emotion-cache-1wivap2, .st-emotion-cache-1vbkxwb {
                white-space: normal !important;
                overflow-wrap: anywhere !important;
                word-break: break-word !important;
            }
            </style>
            """,
            unsafe_allow_html=True
        )
        # Remove index for cleaner display
        filtered_df_display = filtered_df.reset_index(drop=True)

        # Use experimental data editor for editable table
        edited_df = st.data_editor(filtered_df_display, num_rows="dynamic", width='stretch', height=450, disabled=not can_edit)


        if can_edit:
            if st.button("Save", type="primary"):
                change_id = str(uuid.uuid4())
                for _, row in edited_df.iterrows():
                    # Check if max_results exists and is not NaN before converting
                    max_results_value = row.get("max_results")
                    print(max_results_value)
                    max_results = 10
                    if not is_number_parse(max_results_value) or max_results_value is None:
                        max_results = 10
                    else:
                        max_results = int(max_results_value)
                    alert_obj = AlertRequest(
                        topic=row.get("topic", "").strip(),
                        companies=[c.strip() for c in (row.get("companies") or "").split(",") if c.strip()],
                        domains=[d.strip() for d in (row.get("domains") or "").split(",") if d.strip()],
                        classes=[cl.strip() for cl in (row.get("classes") or "").split(",") if cl.strip()],
                        max_results=max_results,
                        drug_names=[d.strip() for d in (row.get("drug_names") or "").split(",") if d.strip()],
                        indications=[i.strip() for i in (row.get("indications") or "").split(",") if i.strip()],
                        trial_phases=[t.strip() for t in (row.get("trial_phases") or "").split(",") if t.strip()],
                        regions=[r.strip() for r in (row.get("regions") or "").split(",") if r.strip()],
                        event_types=[e.strip() for e in (row.get("event_types") or "").split(",") if e.strip()],
                        frequency=row.get("frequency") or "24h",
                        change_id=change_id
                    )
                    logger.info(f"Saved all changes in database{alert_obj}", extra=st.session_state.log_extra)
                    update_config(alert_obj)
                logger.info(f"Deleting rest of the records, change id = {change_id}", extra=st.session_state.log_extra)
                delete_other_change_ids(valid_change_id=change_id)
                logger.info("Saved all changes in database", extra=st.session_state.log_extra)
                st.success("All changes saved successfully.")
                st.rerun()
        # Show notice if user cannot edit
        else:
            st.info("You have read-only access. Editing is disabled for your role.")



