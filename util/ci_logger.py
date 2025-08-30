import streamlit as st
import logging
from datetime import datetime

# ------------------------
# Custom Formatter
# ------------------------
class SimpleFormatter(logging.Formatter):
    def format(self, record):
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        user = getattr(record, "user", "system")
        app_module = getattr(record, "app_module", record.name)
        level = record.levelname
        message = record.getMessage()

        return f"{timestamp} | {user:<8} | {app_module:<10} | {level:<5} | {message}"


def get_logger(app_module, app_logger, log_file):
    # ------------------------
    # Initialize session state
    # ------------------------

    # if "log_extra" not in st.session_state:
    st.session_state.log_extra = {
        "user": "system",
        "app_module": app_module
    }

    # ------------------------
    # Logger setup
    # ------------------------

    logger = logging.getLogger(app_logger)
    if not logger.hasHandlers():  # prevent duplicate handlers on rerun
        handler = logging.FileHandler(log_file)
        handler.setFormatter(SimpleFormatter())
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)

    return logger

def set_logger_user(user):
    st.session_state.log_extra["user"] = user

# ------------------------
# Logging examples
# ------------------------
# logger.info("User refreshed last 500 lines", extra=st.session_state.log_extra)
# logger.warning("Some warning message", extra=st.session_state.log_extra)
# logger.error("Some error occurred", extra=st.session_state.log_extra)

