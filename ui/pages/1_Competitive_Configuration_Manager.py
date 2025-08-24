import os
import sys

# Add project root to sys.path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../../")))

import streamlit as st
from model.ci_workflow_state import AlertRequest
from db.ci_alert_config import init_config_table, load_config, add_config, update_config, delete_config


st.set_page_config(page_title="Alert Config Manager", menu_items={}, page_icon="🅲🅸", layout="wide", initial_sidebar_state="expanded")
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

st.session_state.page = "ci_config"

st.markdown(
        """
        <h2 style="text-align:left; color:#2C3E50; font-size:18px; margin-top:40px;margin-bottom:10px;">
            🚨 Competitive Intelligence Alert Configuration
        </h2>
        """,
        unsafe_allow_html=True
    )
#st.title("🚨 Competitive Intelligence Alert Configuration")

init_config_table()

# if st.button("🔄 Refresh Table"):
#     st.rerun()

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
            📋 CI Alert Configurations
        </h2>
        """,
        unsafe_allow_html=True
    )

with st.sidebar:
    st.markdown("## 📝 Help")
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
    edited_df = st.data_editor(filtered_df_display, num_rows="dynamic", use_container_width=True, height=500)


    if st.button("Save"):
        for _, row in edited_df.iterrows():
            alert_obj = AlertRequest(
                topic=row.get("topic", "").strip(),
                companies=[c.strip() for c in (row.get("companies") or "").split(",") if c.strip()],
                domains=[d.strip() for d in (row.get("domains") or "").split(",") if d.strip()],
                classes=[cl.strip() for cl in (row.get("classes") or "").split(",") if cl.strip()],
                max_results=int(row.get("max_results") or 10),
                drug_names=[d.strip() for d in (row.get("drug_names") or "").split(",") if d.strip()],
                indications=[i.strip() for i in (row.get("indications") or "").split(",") if i.strip()],
                trial_phases=[t.strip() for t in (row.get("trial_phases") or "").split(",") if t.strip()],
                regions=[r.strip() for r in (row.get("regions") or "").split(",") if r.strip()],
                event_types=[e.strip() for e in (row.get("event_types") or "").split(",") if e.strip()],
                frequency=row.get("frequency") or "24h"
            )
            update_config(alert_obj)
        st.success("All changes saved successfully.")
        st.rerun()

