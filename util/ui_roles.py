# util/roles_utils.py

import streamlit as st

# -------------------------
# ACCESS DEFINITIONS
# -------------------------
ACCESS = [
    "store_kb",
    "retrieve_kb",
    "manage_kb",
    "configure_system",
    "config_manager",
    "generate_report",
    "view_report",
    "update_report",
    "config_prompt",
    "view_prompt",
    "view_alerts",
    "update_alerts",
    "alert_score"
]

# -------------------------
# ROLE DEFINITIONS
# -------------------------
ROLES = {
    "admin": {
        "description": "Full access to all system features",
        "access": ACCESS
    },
    "executive": {
        "description": "Read-only access for dashboards and reports",
        "access": ["retrieve_kb", "view_report", "view_prompt", "view_alerts"]
    },
    "config": {
        "description": "Configuration access: manage KB, alerts, prompts, reports",
        "access": ["store_kb", "retrieve_kb", "manage_kb", "config_manager", "config_prompt", "update_alerts"]
    },
    "view": {
        "description": "Basic read-only access",
        "access": ["retrieve_kb", "view_report", "view_prompt", "view_alerts"]
    }
}

# -------------------------
# SESSION ROLE MANAGEMENT
# -------------------------
def set_user_role(role: str):
    """Store the current user's role in session state."""
    if role not in ROLES:
        raise ValueError(f"Invalid role: {role}")
    st.session_state["user_role"] = role

def get_user_role() -> str:
    """Retrieve the current user's role."""
    return st.session_state.get("user_role", "view")

def has_access(section: str) -> bool:
    """
    Check if current user has access to a specific section.
    Section examples: 'store_kb', 'retrieve_kb', 'manage_kb', 'configure_system', 'generate_report', etc.
    """
    role = get_user_role()
    return section in ROLES.get(role, {}).get("access", [])

# -------------------------
# PAGE LEVEL ACCESS DECORATOR
# -------------------------
def require_access(section: str):
    """
    Decorator for functions/pages that require access.
    Usage:
        @require_access("store_kb")
        def page_content():
            ...
    """
    def decorator(func):
        def wrapper(*args, **kwargs):
            if not has_access(section):
                st.warning("You do not have permission to access this section.")
                return
            return func(*args, **kwargs)
        return wrapper
    return decorator

# -------------------------
# DISPLAY ROLE INFO
# -------------------------
def show_role_info():
    """Display current user's role and access info in sidebar."""
    role = get_user_role()
    st.sidebar.markdown(f"**Current Role:** {role.capitalize()}")
    access_list = ROLES.get(role, {}).get("access", [])
    if access_list:
        st.sidebar.markdown("**Access:**")
        for a in access_list:
            st.sidebar.markdown(f"- {a.replace('_', ' ').capitalize()}")

