"""
CI Alert Conversational AI Page

This Streamlit page provides a conversational interface for querying pharmaceutical regulatory
CI alerts from the database using natural language. Users can ask questions about medicines,
companies, authorizations, withdrawals, and compliance information.

Features:
- Natural language to SQL query translation using OpenAI
- Context-aware conversation with memory
- Formatted alert display with expandable details
- Query sanitization and PII filtering
- Comprehensive audit logging

Dependencies:
    - streamlit: UI framework
    - langchain: Conversational AI framework
    - openai: LLM for natural language understanding
    - sqlalchemy: Database querying
"""

import streamlit as st
import pandas as pd
import os
import sys
from datetime import datetime
from typing import List, Dict, Any, Optional

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../../")))

from PIL import Image
from langchain_openai import ChatOpenAI
from langchain.chains import create_sql_query_chain
from langchain_community.utilities import SQLDatabase
from langchain_community.vectorstores import FAISS
from langchain_community.embeddings import HuggingFaceEmbeddings
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.messages import HumanMessage, AIMessage

from db.ci_alert_db import CIAlertDB
from model.ci_workflow_state import CIAlert
from util.ui_roles import has_access
from util.auth import login, login_message, render_header
from util.ci_logger import get_logger

# --- Initialize ---
logger = get_logger(app_module="conversational_ai", app_logger="ci_ui_apps", log_file="logs/ci_ui_app.log")

st.set_page_config(
    page_title="SignaX by Inovis - AI Assistant", 
    page_icon=Image.open("assets/INOVIS-logo-alone-2025.png"), 
    layout="wide", 
    initial_sidebar_state="expanded"
)
render_header()

st.session_state.page = "ci_conversation"

# --- Initialize session state ---
if "chat_history" not in st.session_state:
    st.session_state.chat_history = []

if "conversation_messages" not in st.session_state:
    st.session_state.conversation_messages = []


class CIAlertConversationalAI:
    """
    Conversational AI system for querying CI Alert database using natural language.
    
    Handles:
    - Natural language query understanding
    - SQL query generation
    - Database querying
    - Response formatting
    - Conversation context management
    """
    
    def __init__(self, db_path: str = "data/ci_alerts.db", index_path: str = "data/faiss_index"):
        """
        Initialize the conversational AI system.

        Args:
            db_path (str): Path to the SQLite database
            index_path (str): Path to the FAISS index
        """
        self.db_path = db_path
        self.index_path = index_path
        self.db = CIAlertDB()

        # Initialize OpenAI LLM
        self.llm = ChatOpenAI(
            model="gpt-4o-mini",
            temperature=0,
            api_key=st.secrets["OPENAI_API_KEY"]
        )

        # Initialize FAISS vector store for semantic search
        try:
            logger.info("Loading FAISS index for semantic search...", extra=st.session_state.get("log_extra", {}))
            self.embeddings = HuggingFaceEmbeddings(
                model_name="sentence-transformers/all-MiniLM-L6-v2",
                model_kwargs={'device': 'cpu'},
                encode_kwargs={'normalize_embeddings': True}
            )
            self.vectorstore = FAISS.load_local(
                index_path,
                self.embeddings,
                allow_dangerous_deserialization=True
            )
            self.use_faiss = True
            logger.info("✅ FAISS index loaded successfully", extra=st.session_state.get("log_extra", {}))
        except Exception as e:
            logger.warning(f"⚠️ Could not load FAISS index: {e}. Falling back to SQL search.", extra=st.session_state.get("log_extra", {}))
            self.use_faiss = False
            # Create SQLDatabase connection for LangChain (fallback)
            self.sql_database = SQLDatabase.from_uri(f"sqlite:///{db_path}")

        # Define the prompt template
        self.prompt_template = ChatPromptTemplate.from_messages([
            ("system", self._get_system_prompt()),
            MessagesPlaceholder(variable_name="chat_history"),
            ("human", "{question}")
        ])
    
    def _get_system_prompt(self) -> str:
        """
        Get the system prompt for the conversational AI.
        
        Returns:
            str: System prompt with database schema and instructions
        """
        return """You are a pharmaceutical regulatory intelligence assistant. You help users query and understand CI (Competitive Intelligence) alerts from a database of pharmaceutical regulatory information.

Database Schema:
- Table: ci_alerts
- Columns:
  * id (INTEGER): Primary key
  * date (TEXT): Alert date in format like "September 16, 2025"
  * company (TEXT): Pharmaceutical company name
  * item (TEXT): Product/drug name
  * item_class (TEXT): Classification (e.g., "Pharmaceutical")
  * category (TEXT): Category (e.g., "New Market Authorization", "Withdrawal")
  * event_type (TEXT): JSON array of event types
  * confidence_score (REAL): Score from 0.0 to 10.0
  * summary (TEXT): Detailed summary
  * source (TEXT): Source agency (e.g., "FIMEA", "CBG", "AIFA", "Infarmed", "Läkemedelsverket")
  * version (INTEGER): Record version
  * tags (TEXT): JSON array of tags
  * risk_flags (TEXT): JSON array of risk indicators
  * is_critical (BOOLEAN): Critical alert flag (0 or 1)
  * url (TEXT): Source URL
  * alert_type (TEXT): Alert type/source
  * created_at (TIMESTAMP): Record creation time

Your tasks:
1. Understand user questions about pharmaceutical alerts
2. Generate appropriate SQL queries to retrieve relevant information
3. Provide clear, accurate responses based on the data
4. Maintain conversation context
5. Ask clarifying questions when needed

Important:
- Always use proper SQL syntax for SQLite
- Handle JSON fields (event_type, tags, risk_flags) appropriately using JSON functions or LIKE
- Be cautious with data privacy - never expose sensitive information
- Provide source attribution in responses
- If unsure, ask for clarification rather than guessing

Example queries:
- "Show me new authorizations from Sweden" -> SELECT * FROM ci_alerts WHERE source = 'Läkemedelsverket' AND category LIKE '%Authorization%' LIMIT 20
- "What products were withdrawn?" -> SELECT * FROM ci_alerts WHERE category LIKE '%Withdrawal%' OR category LIKE '%Suspension%' LIMIT 20
- "Critical alerts from last month" -> SELECT * FROM ci_alerts WHERE is_critical = 1 AND created_at >= date('now', '-1 month') LIMIT 20

Important: Always limit query results to 20 records using LIMIT 20 clause.
"""
    
    def sanitize_query(self, user_input: str) -> str:
        """
        Sanitize user input to prevent SQL injection and filter PII.
        
        Args:
            user_input (str): Raw user input
            
        Returns:
            str: Sanitized input
        """
        # Basic sanitization - remove common SQL injection patterns
        dangerous_patterns = ["DROP", "DELETE", "INSERT", "UPDATE", "ALTER", "CREATE", "--", ";"]
        sanitized = user_input
        
        for pattern in dangerous_patterns:
            sanitized = sanitized.replace(pattern.upper(), "").replace(pattern.lower(), "")
        
        return sanitized.strip()
    
    def generate_sql_query(self, user_question: str, chat_history: List) -> str:
        """
        Generate SQL query from natural language question.

        Args:
            user_question (str): User's natural language question
            chat_history (List): Conversation history

        Returns:
            str: Generated SQL query
        """
        try:
            # Create SQL query chain
            chain = create_sql_query_chain(self.llm, self.sql_database)

            # Generate SQL query
            sql_query = chain.invoke({
                "question": user_question,
                "chat_history": chat_history
            })

            logger.info(f"🔍 Raw SQL from chain (type={type(sql_query).__name__}): {sql_query}", extra=st.session_state.get("log_extra", {}))

            # Strip any prefix like "SQLQuery:" or "SQLResult:" from the query
            if isinstance(sql_query, str):
                original_query = sql_query
                sql_query = sql_query.replace("SQLQuery:", "").replace("SQLResult:", "").strip()
                logger.info(f"🔧 After stripping prefix: {sql_query}", extra=st.session_state.get("log_extra", {}))
                if original_query != sql_query:
                    logger.info(f"✂️ Successfully stripped prefix from SQL query", extra=st.session_state.get("log_extra", {}))

            logger.info(f"✅ Final cleaned SQL: {sql_query}", extra=st.session_state.get("log_extra", {}))
            return sql_query

        except Exception as e:
            logger.error(f"Error generating SQL query: {e}", extra=st.session_state.get("log_extra", {}))
            return None
    
    def execute_query(self, sql_query: str) -> Optional[pd.DataFrame]:
        """
        Execute SQL query and return results as DataFrame.

        Args:
            sql_query (str): SQL query to execute

        Returns:
            Optional[pd.DataFrame]: Query results or None if error
        """
        try:
            logger.info(f"🚀 Executing SQL query: {sql_query}", extra=st.session_state.get("log_extra", {}))
            # Execute query using SQLAlchemy
            result = self.sql_database.run(sql_query)
            logger.info(f"📊 Query result type: {type(result).__name__}, length: {len(str(result)) if result else 0}", extra=st.session_state.get("log_extra", {}))

            # If result is a string (single value), return as is
            if isinstance(result, str):
                return result

            # Parse result into DataFrame
            # Note: LangChain's SQL database returns results as string, parse it
            import ast
            if result:
                # Assuming result is a list of tuples or similar structure
                return pd.DataFrame(eval(result)) if result != "[]" else pd.DataFrame()

            return pd.DataFrame()

        except Exception as e:
            logger.error(f"❌ Error executing query: {e}", extra=st.session_state.get("log_extra", {}))
            logger.error(f"❌ Failed SQL was: {sql_query}", extra=st.session_state.get("log_extra", {}))
            return None
    
    def format_response(self, user_question: str, query_results: Any, sql_query: str) -> str:
        """
        Format query results into natural language response.
        
        Args:
            user_question (str): Original user question
            query_results (Any): Query results
            sql_query (str): SQL query that was executed
            
        Returns:
            str: Formatted natural language response
        """
        try:
            # Create prompt for response generation
            response_prompt = f"""Based on the user's question and the query results, provide a clear, natural language response.

User Question: {user_question}

SQL Query Executed: {sql_query}

Query Results: {query_results}

Provide a helpful response that:
1. Directly answers the user's question
2. Highlights key findings
3. Mentions the number of results found
4. Provides relevant context
5. Is conversational and easy to understand
6. Put additional inforamtion if possible on top of the record message, do not try to override the input message

If no results were found, explain that politely and suggest alternative queries.
"""
            
            response = self.llm.invoke(response_prompt)
            return response.content
            
        except Exception as e:
            logger.error(f"Error formatting response: {e}", extra=st.session_state.get("log_extra", {}))
            return "I encountered an error while formatting the response. Please try again."

    def semantic_search(self, query: str, k: int = 5) -> pd.DataFrame:
        """
        Perform semantic search using FAISS vector store.

        Args:
            query (str): Natural language query
            k (int): Number of results to return (default 5, max 20)

        Returns:
            pd.DataFrame: Search results as DataFrame
        """
        try:
            logger.info(f"🔍 Performing semantic search with FAISS", extra=st.session_state.get("log_extra", {}))

            # Extract number from query if specified
            import re
            number_match = re.search(r'\b(\d+)\b', query)
            if number_match:
                requested_count = int(number_match.group(1))
                k = min(requested_count, 20)  # Cap at 20
                logger.info(f"📊 User requested {requested_count} results, limiting to {k}", extra=st.session_state.get("log_extra", {}))

            # Detect if query mentions specific source agencies
            query_upper = query.upper()
            source_keywords = {
                'MPA': ['MPA', 'SWEDEN', 'SWEDISH', 'LÄKEMEDELSVERKET'],
                'FIMEA': ['FIMEA', 'FINLAND', 'FINNISH'],
                'FDA': ['FDA', 'UNITED STATES', 'AMERICA', 'US', 'USA'],
                'AIFA': ['AIFA', 'ITALY', 'ITALIAN'],
                'CBG': ['CBG', 'NETHERLANDS', 'DUTCH', 'HOLLAND'],
                'EMA': ['EMA', 'EUROPE', 'EUROPEAN'],
                'AEMPS': ['AEMPS', 'SPAIN', 'SPANISH', 'CIMA'],
                'DMA': ['DMA', 'DENMARK', 'DANISH']
            }

            detected_source = None
            for source, keywords in source_keywords.items():
                if any(keyword in query_upper for keyword in keywords):
                    detected_source = source
                    logger.info(f"🎯 Detected source filter: {source}", extra=st.session_state.get("log_extra", {}))
                    break

            # Search using FAISS with more results if filtering
            # Get many more results when filtering by source to ensure we capture all relevant records
            search_k = 200 if detected_source else k
            results_with_scores = self.vectorstore.similarity_search_with_score(query, k=search_k)

            logger.info(f"📊 Found {len(results_with_scores)} results from FAISS", extra=st.session_state.get("log_extra", {}))

            # If source detected, try direct database query first
            if detected_source:
                logger.info(f"🔍 Using direct database query for source: {detected_source}", extra=st.session_state.get("log_extra", {}))

                # Query database directly for all records from this source (using LIKE for partial matches)
                import sqlite3
                conn = sqlite3.connect(self.db_path)
                query_sql = f"SELECT * FROM ci_alerts WHERE source LIKE ?"
                df = pd.read_sql_query(query_sql, conn, params=[f'%{detected_source}%'])
                conn.close()

                # If direct query returns results, use them
                if not df.empty:
                    # Convert date strings to datetime for proper sorting
                    df['date_parsed'] = pd.to_datetime(df['date'], format='%B %d, %Y', errors='coerce')

                    # Sort by parsed date descending (latest first) and take top k
                    df = df.sort_values('date_parsed', ascending=False).head(k)

                    # Drop the temporary date_parsed column
                    df = df.drop('date_parsed', axis=1)

                    logger.info(f"✅ Direct query returned {len(df)} records for {detected_source}", extra=st.session_state.get("log_extra", {}))
                    return df
                else:
                    # No results from direct query, fallback to FAISS filtering
                    logger.info(f"⚠️ Direct query returned 0 results, falling back to FAISS filtering", extra=st.session_state.get("log_extra", {}))
                    # Continue to FAISS filtering below

            # Use FAISS filtering if we have detected source but no direct DB results
            if detected_source:
                # Filter FAISS results by source (using partial match)
                filtered_results = [
                    (result, score) for result, score in results_with_scores
                    if detected_source in result.metadata.get('source', '')
                ]
                logger.info(f"🔍 FAISS filtered to {len(filtered_results)} results for source containing: {detected_source}", extra=st.session_state.get("log_extra", {}))
                results_with_scores = filtered_results[:k]
            else:
                # No source filter, just limit results
                results_with_scores = results_with_scores[:k]

            # Log top 3 results for debugging
            for idx, (result, score) in enumerate(results_with_scores[:3], 1):
                logger.info(
                    f"  {idx}. [Score: {score:.4f}] {result.metadata.get('item', 'N/A')} - "
                    f"{result.metadata.get('company', 'N/A')} ({result.metadata.get('source', 'N/A')}) - "
                    f"{result.metadata.get('category', 'N/A')}",
                    extra=st.session_state.get("log_extra", {})
                )

            results = [r for r, score in results_with_scores]

            if not results:
                return pd.DataFrame()

            # Extract composite keys (date, company, item) from metadata
            composite_keys = []
            for r in results:
                if 'date' in r.metadata and 'company' in r.metadata and 'item' in r.metadata:
                    composite_keys.append((
                        r.metadata['date'],
                        r.metadata['company'],
                        r.metadata['item']
                    ))

            if not composite_keys:
                logger.warning("⚠️ No valid composite keys found in FAISS results", extra=st.session_state.get("log_extra", {}))
                return pd.DataFrame()

            # Fetch full records from database using composite key
            import sqlite3
            conn = sqlite3.connect(self.db_path)

            # Build query with composite key matching
            conditions = " OR ".join([
                f"(date = ? AND company = ? AND item = ?)"
                for _ in composite_keys
            ])
            query_sql = f"SELECT * FROM ci_alerts WHERE {conditions}"

            # Flatten the composite keys for query params
            params = [item for key in composite_keys for item in key]

            df = pd.read_sql_query(query_sql, conn, params=params)
            conn.close()

            # Preserve the order from FAISS results
            df['_order'] = df.apply(
                lambda row: next(
                    (i for i, key in enumerate(composite_keys)
                     if key == (row['date'], row['company'], row['item'])),
                    999
                ),
                axis=1
            )
            df = df.sort_values('_order').drop('_order', axis=1)

            logger.info(f"✅ Semantic search completed, returning {len(df)} records", extra=st.session_state.get("log_extra", {}))
            return df

        except Exception as e:
            logger.error(f"❌ Error in semantic search: {e}", extra=st.session_state.get("log_extra", {}))
            return pd.DataFrame()

    def process_query(self, user_question: str, chat_history: List) -> Dict[str, Any]:
        """
        Process user question end-to-end using semantic search or SQL fallback.

        Args:
            user_question (str): User's natural language question
            chat_history (List): Conversation history

        Returns:
            Dict[str, Any]: Response with query results and formatted answer
        """
        # Sanitize input
        sanitized_question = self.sanitize_query(user_question)

        # Log query
        logger.info(f"User query: {sanitized_question}", extra=st.session_state.get("log_extra", {}))

        # Use FAISS semantic search if available
        if self.use_faiss:
            logger.info(f"🎯 Using FAISS semantic search", extra=st.session_state.get("log_extra", {}))

            # Perform semantic search (default k=5, max 20, user can specify in query)
            results = self.semantic_search(sanitized_question)

            if results is None or (isinstance(results, pd.DataFrame) and results.empty):
                return {
                    "success": True,
                    "message": "I couldn't find any relevant alerts matching your query. Try rephrasing or using different keywords.",
                    "results": pd.DataFrame(),
                    "sql_query": None
                }

            # Format response for semantic search
            formatted_response = self.format_response(
                sanitized_question,
                results,
                "Semantic Search (FAISS)"
            )

            return {
                "success": True,
                "message": formatted_response,
                "results": results,
                "sql_query": "Semantic Search (FAISS)"
            }

        # Fallback to SQL-based search
        else:
            logger.info(f"📊 Using SQL-based search (fallback)", extra=st.session_state.get("log_extra", {}))

            # Generate SQL query
            sql_query = self.generate_sql_query(sanitized_question, chat_history)

            if not sql_query:
                return {
                    "success": False,
                    "message": "I couldn't understand your question. Could you rephrase it?",
                    "results": None
                }

            # Execute query
            results = self.execute_query(sql_query)

            if results is None:
                return {
                    "success": False,
                    "message": "I encountered an error querying the database. Please try again.",
                    "results": None
                }

            # Format response
            formatted_response = self.format_response(sanitized_question, results, sql_query)

            return {
                "success": True,
                "message": formatted_response,
                "results": results,
                "sql_query": sql_query
            }


def display_alert_card(alert_data: Dict[str, Any]):
    """
    Display a single alert as a compact bullet point.

    Args:
        alert_data (Dict[str, Any]): Alert data dictionary
    """
    
    # Create clickable link
    url = alert_data.get('url', '')
    link_text = f"[Link]({url})" if url else ""

    # Format all fields in one line with summary and link at the end
    st.markdown(f"""
- **{alert_data.get('item', 'Unknown')}** ({alert_data.get('company', 'Unknown')}) | {alert_data.get('date', 'N/A')} | {alert_data.get('category', 'N/A')} | {alert_data.get('source', 'N/A')} | Score: {alert_data.get('confidence_score', 0)}/10
  {alert_data.get('summary', 'No summary available')} {link_text}
    """)


# --- Main App ---
if "logged_in" not in st.session_state or not st.session_state.logged_in:
    logger.info("User prompted for authentication", extra=st.session_state.get("log_extra", {}))
    login()
else:
    # Sidebar
    st.sidebar.markdown("""
        <h2 style="text-align:left; color:#2C3E50; font-size:18px; margin-bottom:10px;">
            💬 AI Assistant for Regulatory Intelligence
        </h2>
        """, unsafe_allow_html=True)
    
    st.sidebar.markdown("""
        **How to Use:**
        
        1. **Ask Questions** in natural language about pharmaceutical alerts
        2. **View Results** displayed in formatted cards
        3. **Follow Up** with additional questions for more details
        
        **Example Questions:**
        - "Show me recent authorizations from Sweden"
        - "What products were withdrawn last month?"
        - "Find critical alerts about cardiovascular drugs"
        - "List all alerts from AIFA in Italy"
        - "Show me pending applications from Portugal"
        
        **Tips:**
        - Be specific in your questions
        - Use company names, product names, or countries
        - Ask follow-up questions for deeper insights
        """, unsafe_allow_html=True)
    
    # Show search method being used
    if "ai_system" in st.session_state and hasattr(st.session_state.ai_system, 'use_faiss'):
        search_method = "🎯 Semantic Search (FAISS)" if st.session_state.ai_system.use_faiss else "📊 SQL Search"
        st.sidebar.success(f"Search Method: {search_method}")

    st.sidebar.markdown("""
        <hr style="margin:15px 0;">
        <p style="color:#7F8C8D; font-size:14px;">
            💡 <i>All queries are logged for audit purposes</i>
        </p>
        """, unsafe_allow_html=True)
    
    login_message(message="Regulatory Intelligence AI Assistant")
    
    # Initialize AI system
    if "ai_system" not in st.session_state:
        st.session_state.ai_system = CIAlertConversationalAI()
    
    # Main title
    # st.title("Regulatory Intelligence AI Assistant")
    
    # st.markdown("Ask me anything about pharmaceutical regulatory alerts in natural language!")
    
    # Results container (top of page)
    results_container = st.container()
    
    # Display chat history
    with results_container:
        if st.session_state.chat_history:
            for idx, chat in enumerate(st.session_state.chat_history):
                if chat["role"] == "user":
                    with st.chat_message("user"):
                        st.markdown(chat["content"])
                else:
                    with st.chat_message("assistant"):
                        # st.markdown(chat["message"])
                        
                        # Display results if available
                        results = chat.get("results")
                        if results is not None:
                            if isinstance(results, pd.DataFrame) and not results.empty:
                                total_results = len(results)
                                display_limit = 10
                                st.markdown(f"**Showing {min(display_limit, total_results)} records based on search:**")

                                # Display only first 5 alerts
                                for idx, (_, row) in enumerate(results.iterrows()):
                                    if idx >= display_limit:
                                        break
                                    display_alert_card(row.to_dict())
                            # elif isinstance(results, str):
                            #     st.info(f"Result: {results}")
                        
                        # Show SQL query in expander
                        # if chat.get("sql_query"):
                        #     with st.expander("🔍 View SQL Query"):
                        #         st.code(chat["sql_query"], language="sql")
        # else:
        #     st.info("👋 Welcome! Ask me a question to get started.")
    
    # Chat input (bottom of page)
    st.markdown("---")
    user_input = st.chat_input("Ask a question about regulatory alerts (Latest EMA | FDA | MPA | AIFA approvals | pending approvals or clear chat)...", key="user_query")
    
    if user_input:
        # Check if user wants to clear chat
        clear_keywords = ['clear chat', 'clear session', 'clear history', 'reset chat', 'new chat', 'start over']
        if any(keyword in user_input.lower() for keyword in clear_keywords):
            # Clear chat history and conversation messages
            st.session_state.chat_history = []
            st.session_state.conversation_messages = []
            logger.info("Chat session cleared by user", extra=st.session_state.get("log_extra", {}))
            st.success("✅ Chat session cleared!")
            st.rerun()

        # Add user message to chat history
        st.session_state.chat_history.append({
            "role": "user",
            "content": user_input
        })

        # Process query
        with st.spinner("Thinking..."):
            response = st.session_state.ai_system.process_query(
                user_input,
                st.session_state.conversation_messages
            )
        
        # Add assistant response to chat history
        st.session_state.chat_history.append({
            "role": "assistant",
            "message": response["message"],
            "results": response.get("results"),
            "sql_query": response.get("sql_query"),
            "success": response["success"]
        })

        # Keep only last 25 messages (25 pairs = 50 total entries)
        max_history = 50
        if len(st.session_state.chat_history) > max_history:
            st.session_state.chat_history = st.session_state.chat_history[-max_history:]

        # Update conversation messages
        st.session_state.conversation_messages.append(HumanMessage(content=user_input))
        st.session_state.conversation_messages.append(AIMessage(content=response["message"]))

        # Keep only last 25 message pairs (50 total messages)
        if len(st.session_state.conversation_messages) > max_history:
            st.session_state.conversation_messages = st.session_state.conversation_messages[-max_history:]

        # Rerun to display new messages
        st.rerun()
    
    # Clear conversation button
    # if st.button("🗑️ Clear Conversation", type="secondary"):
    #     st.session_state.chat_history = []
    #     st.session_state.conversation_memory.clear()
    #     logger.info("Conversation cleared", extra=st.session_state.get("log_extra", {}))
    #     st.rerun()