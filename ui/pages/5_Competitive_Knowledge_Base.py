import streamlit as st
import pandas as pd
import os
import sys
from pathlib import Path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../../")))

from PIL import Image

from util.rag_utils import add_document, retrieve, delete_document, collection, list_documents, get_full_knowledge_base
from util.ui_roles import has_access
from util.auth import login, login_message,render_header
from util.ci_logger import get_logger

# -------------------------
# STREAMLIT PAGE CONFIG
# -------------------------
st.set_page_config(
    page_title="SignaX by Inovis - Knowledge Base",
    page_icon=Image.open("assets/INOVIS-logo-alone-2025.png"),
    layout="wide",
    initial_sidebar_state="expanded"
)
logger = get_logger(app_module="knowledge base", app_logger="ci_ui_apps", log_file="logs/ci_ui_app.log")

render_header()

if "logged_in" not in st.session_state or not st.session_state.logged_in:
    logger.info("User prompted for authentication", extra=st.session_state.log_extra)
    login()
else:

    login_message(message="Internal Knowledge Base (RAG)")

    # Sidebar: section selection
    section = st.sidebar.selectbox(
        "Select Section",
        ["Store New Knowledge Base", "Retrieve Data from Knowledge Base", "Manage Stored Knowledge Base", "Retrieve Entire Knowledge Base"]
    )

    # Sidebar help text based on section
    if section == "Store New Knowledge Base" and not has_access("store_kb"):
        st.warning("You do not have access to store documents.")
    elif section in ["Retrieve Data from Knowledge Base", "Retrieve Entire Knowledge Base"] and not has_access("retrieve_kb"):
        st.warning("You do not have access to retrieve KB data.")
    elif section == "Manage Stored Knowledge Base" and not has_access("manage_kb"):
        st.warning("You do not have access to manage stored documents.")
    else:
        if section == "Store New Knowledge Base":
            st.sidebar.markdown(
                """
                ### Help: Store KB
                - Upload **PDF, Markdown, or TXT** files  
                - Optionally **enrich metadata** using OpenAI  
                - Each uploaded document gets stored in the KB for retrieval later
                """
            )

        elif section == "Retrieve Data from Knowledge Base":
            st.sidebar.markdown(
                """
                ### Help: Retrieve KB
                - Enter a **search query**  
                - Adjust the slider to choose how many chunks to fetch  
                - Results include **similarity score**, source, and content snippet
                """
            )

        elif section == "Manage Stored Knowledge Base":
            st.sidebar.markdown(
                """
                ### Help: Manage KB
                - View stored documents (shows 5 by default)  
                - Type in search box (≥2 chars) to filter by ID or Source  
                - Delete unwanted documents directly from the KB
                """
            )

    # -------------------------
    # Section 1: Store New Knowledge Base
    # -------------------------
    if section == "Store New Knowledge Base" and has_access("store_kb"):
        st.markdown(
            """
            <h2 style="text-align:left; color:#2C3E50; font-size:16px;margin-bottom:10px;">
                Upload documents to KB
            </h2>
            """,
            unsafe_allow_html=True
        )
        uploaded_files = st.file_uploader(
            "Upload PDF, Markdown, or TXT files",
            type=["pdf", "md", "txt"],
            accept_multiple_files=True
        )

        if uploaded_files:
            enrich_metadata = st.checkbox("Enrich metadata using LLM (OpenAI)", value=True)
            for uploaded_file in uploaded_files:
                temp_path = Path(f"./temp_{uploaded_file.name}")
                with open(temp_path, "wb") as f:
                    f.write(uploaded_file.getbuffer())
                
                add_document(str(temp_path), doc_id=uploaded_file.name, enrich=enrich_metadata)
                os.remove(temp_path)
                st.success(f"{uploaded_file.name} uploaded and processed!")
                logger.info(f"Uploaded file {uploaded_file.name} in knowledge base", extra=st.session_state.log_extra)

    # -------------------------
    # Section 2: Retrieve Data from Knowledge Base
    # -------------------------
    elif section == "Retrieve Data from Knowledge Base" and has_access("retrieve_kb"):
        st.markdown(
            """
            <h2 style="text-align:left; color:#2C3E50; font-size:16px; margin-bottom:10px;">
                Query Internal KB
            </h2>
            """,
            unsafe_allow_html=True
        )
        query = st.text_input("Enter your query here")
        top_k = st.slider("Number of chunks to retrieve", min_value=1, max_value=10, value=2)

        if st.button("Retrieve", type="primary"):
            if not query.strip():
                st.warning("Please enter a query first.")
            else:
                logger.info(f"Retrieving content from knowledge base using query {query}", extra=st.session_state.log_extra)
                hits = retrieve(query, top_k=top_k)
                if not hits:
                    st.info("No relevant content found.")
                else:
                    for i, (doc, meta, score) in enumerate(hits, 1):
                        st.markdown(f"""
                            <h2 style="text-align:left; color:#2C3E50; font-size:16px; margin-bottom:10px;">
                                Hit {i} | Similarity: {score:.3f}
                            </h2>
                            """,
                            unsafe_allow_html=True
                        )
                        st.markdown(f"**Source:** {meta.get('source')}")
                        st.markdown(f"**Content snippet:**\n```\n{doc[:1000]}...\n```")

    # -------------------------
    # Section 3: Manage Stored Knowledge Base
    # -------------------------
    elif section == "Manage Stored Knowledge Base" and has_access("manage_kb"):
        st.markdown(
            """
            <h2 style="text-align:left; color:#2C3E50; font-size:16px; margin-bottom:10px;">
                Manage Documents
            </h2>
            """,
            unsafe_allow_html=True
        )
        all_docs = list_documents()
        if all_docs:
            search_text = st.text_input("Type to search documents by ID or Source")

            # Show filtered docs if search text has at least 2 characters
            if search_text.strip() and len(search_text.strip()) >= 2:
                filtered_docs = [
                    (doc_id, meta, doc) for doc_id, meta, doc in all_docs
                    if search_text.lower() in doc_id.lower() or search_text.lower() in meta.get("source", "").lower()
                ]
            else:
                filtered_docs = all_docs[:5]  # Show first 5 by default

            if filtered_docs:
                for doc_id, meta, doc in filtered_docs:
                    snippet = doc[:200] + ("..." if len(doc) > 200 else "")
                    
                    container = st.container()
                    with container:
                        cols = st.columns([3, 4, 1])
                        with cols[0]:
                            st.markdown(f"**ID:** {doc_id}")
                            st.markdown(f"**Source:** {meta.get('source')}")
                        with cols[1]:
                            st.markdown(f"**Snippet:**\n```\n{snippet}\n```")
                        with cols[2]:
                            if st.button("Delete", key=f"del_{doc_id}", use_container_width=True):
                                delete_document(doc_id)
                                st.success(f"Deleted document: {doc_id}")
                                logger.info(f"Deleted document from knowledge base {doc_id}", extra=st.session_state.log_extra)
                                st.rerun()
                        st.markdown("---")
            else:
                st.info("No documents match your search.")
    # -------------------------
    # Section 4: Retrieve Entire Data from Knowledge Base
    # -------------------------
    elif section == "Retrieve Entire Knowledge Base" and has_access("retrieve_kb"):
        st.markdown(
            """
            <h2 style="text-align:left; color:#2C3E50; font-size:16px; margin-bottom:10px;">
                🔍 Retrieve Entire Knowledge Base
            </h2>
            """,
            unsafe_allow_html=True
        )

        if st.button("Retrieve", type="primary"):
            logger.info(f"Retrieving entire content from knowledge base", extra=st.session_state.log_extra)
            result = get_full_knowledge_base()
            if not result:
                st.info("No relevant content found.")
            else:
                st.markdown(f"{result}")

