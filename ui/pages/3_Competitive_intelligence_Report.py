import streamlit as st
import pandas as pd
import os

import sys
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../../")))
from db.ci_report_store import get_reports, init_db

# --- Initialize DB ---
init_db()


st.set_page_config(page_title="Executive CI Reports", page_icon="🅲🅸", layout="wide", initial_sidebar_state="expanded")
st.markdown(
    """
    <link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg'><text y='32' font-size='32'>🅲🅸</text></svg>">
    """,
    unsafe_allow_html=True
)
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


# --- Hide Streamlit Deploy Button ---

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

st.session_state.page = "ci_report"

# --- Sidebar Instructions ---

st.sidebar.markdown("""
        <h2 style="text-align:left; color:#2C3E50; font-size:18px; margin-bottom:10px;">
            📘 How to Download CI reports
        </h2>
        """,
        unsafe_allow_html=True)
st.sidebar.markdown(
    """
    **Search**  
    - Use the search box to filter reports by **company name** or **item**.

    **Select Reports**  
    - Check the box next to the reports you want to download. 

    **Download**  
    - Use the download button(s) above the table to get the PDF files. 
    """,
        unsafe_allow_html=True
)
st.sidebar.markdown(
    """
    <hr style="margin:15px 0;">
    <p style="color:#7F8C8D; font-size:14px;">
        💡 <i>Tip: You can select multiple reports and download them individually.</i>
    </p>
    """,
    unsafe_allow_html=True
)



st.markdown(
    """
    <h2 style="text-align:left; color:#2C3E50; font-size:18px; margin-top:40px;margin-bottom:10px;">
        📊 Executive Competitive Intelligence Reports
    </h2>
    """,
    unsafe_allow_html=True
)

# --- Fetch reports ---
reports = get_reports()

if not reports:
    st.warning("⚠️ No reports available yet.", icon="⚠️")
else:
    df = pd.DataFrame([r.model_dump() for r in reports])
    df = df.reset_index(drop=True)

    # --- Search ---
    search_term = st.text_input("🔍 Search Reports", placeholder="Enter company or item...")
    if search_term:
        df = df[df.apply(lambda row: search_term.lower() in row.astype(str).str.lower().to_string(), axis=1)]

    # --- Prepare dataframe for display ---
    df_display = df.copy()
    df_display["Download"] = df_display["report_pdf_link"].apply(
        lambda path: "Available" if os.path.exists(path) else "Missing"
    )
    df_display["Select"] = False  # checkbox column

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
        use_container_width=True,
    )

    # --- Download button(s) above the table ---
    selected_rows = edited_df[edited_df["Select"] == True]
    with download_container:
        if not selected_rows.empty:
            for idx, row in selected_rows.iterrows():
                pdf_path = row["report_pdf_link"]
                if os.path.exists(pdf_path):
                    with open(pdf_path, "rb") as f:
                        st.download_button(
                            label=f"📥 Download {os.path.basename(pdf_path)}",
                            data=f,
                            file_name=os.path.basename(pdf_path),
                            mime="application/pdf",
                            key=f"download_{idx}"
                        )

