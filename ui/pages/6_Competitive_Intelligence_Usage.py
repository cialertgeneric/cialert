import streamlit as st
import os, sys
from datetime import datetime

# Add project root
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../../")))

from util.auth import login, login_message
from util.ci_logger import get_logger

logger = get_logger(app_module="usage", app_logger="ci_ui_apps", log_file="logs/ci_ui_app.log")

def render_header():
    st.markdown(
        """
        <div style="border-bottom:2px solid #2C3E50; padding-bottom:0px; margin-bottom:0px;">
            <h2 style="color:#2C3E50; margin-top:-30px; font-size:22px;">
                🅲🅸 Competitive Intelligence System Portal
            </h2>
        </div>
        """,
        unsafe_allow_html=True
    )

# -------------------------
# PAGE CONFIG
# -------------------------
st.set_page_config(
    page_title="How to Use CI Alerts Portal",
    page_icon="📖",
    layout="wide",
    initial_sidebar_state="expanded"
)
render_header()

# -------------------------
# AUTH CHECK
# -------------------------
if "logged_in" not in st.session_state or not st.session_state.logged_in:
    logger.info("User prompted for authentication", extra=st.session_state.log_extra)
    login()
else:
    login_message(message="📖 How to Use the Competitive Intelligence (CI) Alerts Portal")
    
    logger.info("Loading help guide for portal users", extra=st.session_state.log_extra)
    st.info("This guide explains how to navigate and use each section of the CI Alerts Portal based on your role.")

    # -------------------------
    # QUICK NAVIGATION
    # -------------------------
    st.markdown(
                f"""
                <h2 style="text-align:left; color:#2C3E50; font-size:18px; margin-bottom:-10px;">
                    🔗 Quick Navigation
                </h2>
                """,
                unsafe_allow_html=True
    )
    pages = {
        "Login & Roles": "#login--roles",
        "Dashboard": "#dashboard",
        "Configuration": "#configuration",
        "Prompt Management": "#prompt-management",
        "CI Reports": "#ci-reports",
        "How-to Guide Page": "#how-to-guide-page"
    }
    for name, link in pages.items():
        st.markdown(f"- [{name}]({link})")

    # -------------------------
    # LOGIN
    # -------------------------
    st.markdown(
                f"""
                <h2 style="text-align:left; color:#2C3E50; font-size:18px; margin-bottom:-10px;">
                    🔐 Login & Roles
                </h2>
                """,
                unsafe_allow_html=True
    )
    st.markdown("""
    - Enter **username** and **password** to access.  
    - Role is shown in the top bar after login.  
    - Roles:  
        - **Executive** → View dashboard & reports only.  
        - **Analyst** → Generate reports + view dashboard.  
        - **Admin** → Full access (manage alerts, prompts, config).  
        - **Viewer** → Read-only.  
    - Logout is available as a link in the header.
    """)

    # -------------------------
    # DASHBOARD
    # -------------------------
    st.markdown(
                f"""
                <h2 style="text-align:left; color:#2C3E50; font-size:18px; margin-bottom:-10px;">
                    📊 Dashboard
                </h2>
                """,
                unsafe_allow_html=True
    )
    st.markdown("""
    The **dashboard** is the landing page for all users.  
    It shows CI Alerts, key stats, and lets you filter + explore alerts.  

    **Key Metrics (top cards):**  
    - 🔔 **Total Alerts** – number of alerts in the system.  
    - 🏢 **Companies Tracked** – unique companies with alerts.  
    - 📦 **Categories** – distribution of alert categories.  
    - 🎯 **Average Confidence Score** – indicator of alert quality.  
    - 📅 **Alerts Today** – alerts created in the last 24h.  

    **Alert Cards:**  
    - Show company, item, category, event type, score, tags, risks, and source link.  
    - Each alert has a **checkbox** for selecting it.  
    - Users can then:  
        - **Execute Alert Summary** → generate structured CI report.  
        - **Delete Report** (Admin/Analyst).  
    - Bottom shows **selected alerts count**.  

    **Sidebar Filters:**  
    - Company, Item, Category, Event Type → multi-select filters.  
    - Confidence Score → slider to limit by score.  
    - Date Range → filter by date.  
    - Max Results → limit total displayed.  
    """)

    # -------------------------
    # CONFIG
    # -------------------------
    st.markdown(
                f"""
                <h2 style="text-align:left; color:#2C3E50; font-size:18px; margin-bottom:-10px;">
                    ⚙️ Configuration
                </h2>
                """,
                unsafe_allow_html=True
    )
    st.markdown("""
    The **Configuration Page** is mainly for **Admins**.  

    Features:  
    - Manage global **system settings**.  
    - Configure **external integrations** (SERP API, RAG vector DB, etc).  
    - API keys or service credentials may be stored here securely.  
    - Adjust **default filters**, categories, thresholds for alerts.  

    Executives/Viewers usually don’t need this page.
    """)

    # -------------------------
    # PROMPT MANAGEMENT
    # -------------------------
    st.markdown(
                f"""
                <h2 style="text-align:left; color:#2C3E50; font-size:18px; margin-bottom:-10px;">
                    ✍️ Prompt Management
                </h2>
                """,
                unsafe_allow_html=True
    )
    st.markdown("""
    Prompts define **how alerts and reports are summarized** by the LLM.  

    **Features:**  
    - List of saved prompts (name, description).  
    - Add/Edit/Delete prompts (Admin & Analyst only).  
    - Each prompt can be customized with:  
        - **Summary length** (short/medium/long).  
        - **Focus** (strategic, operational, risks, opportunities).  
        - **Language constraints** (English only, formal, etc).  
    - When generating reports, users can select a prompt.  

    ⚠️ Executives/Viewers cannot edit prompts.  
    """)

    # -------------------------
    # REPORTS
    # -------------------------
    st.markdown(
                f"""
                <h2 style="text-align:left; color:#2C3E50; font-size:18px; margin-bottom:-10px;">
                    📝 CI Reports
                </h2>
                """,
                unsafe_allow_html=True
    )
    st.markdown("""
    The **Reports Page** is where structured Competitive Intelligence outputs are stored.  

    **Report Workflow:**  
    1. Select alerts in the Dashboard.  
    2. Click **Execute Alert Summary** → generates report.  
    3. Reports are stored here with metadata.  

    **Report Table:**  
    - Columns include: Report ID, Company, Category, Date, Confidence Score, Report Link.  
    - Reports can be opened in a new tab (PDF/HTML).  
    - Admins/Analysts can delete reports.  

    **Report Structure:**  
    - 📌 Subject  
    - 📝 Summary (6–8 sentences, main content only)  
    - 🔑 Key Findings  
    - 📈 Strategic Impact  
    - 🚀 Implications & Next Steps  
    """)

