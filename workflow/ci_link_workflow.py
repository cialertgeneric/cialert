import sys
import os

# Add project root to sys.path so modules can be imported from parent directories
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../../")))

import openai
import json
from langchain_core.runnables import RunnableLambda
from model.ci_workflow_state import NewsArticle, CIWorkflowState, AlertRequest
import streamlit as st
from langgraph.checkpoint.memory import InMemorySaver
import uuid
from typing import List, Optional
from langgraph.graph import StateGraph
from tools.summarize_articles import summarize_pharma_articles
from tools.ci_alerts import create_ci_alerts
from db.ci_alert_db import CIAlertDB

# --- Build LangGraph workflow ---
def build_langgraph():
    print("[INFO] Building LangGraph workflow...")

    # Create a state graph based on the CIWorkflowState schema
    g = StateGraph(state_schema=CIWorkflowState)

    # Add nodes (steps) in the workflow
    g.add_node("summarize", summarize_pharma_articles)  # Step: summarize articles
    g.add_node("cialert", create_ci_alerts)             # Step: create CI alerts
    print("[INFO] Added workflow nodes: summarize -> cialert")

    # Define flow of execution: summarize → cialert
    g.add_edge("summarize", "cialert")
    print("[INFO] Defined graph edges.")

    # Define entry and finish points
    g.set_entry_point("summarize")
    g.set_finish_point("cialert")
    print("[INFO] Set entry and finish points.")

    # Compile graph with an in-memory checkpointer
    compiled_graph = g.compile(checkpointer=InMemorySaver(), name="ci_link_graph")
    print("[INFO] LangGraph workflow compiled successfully.")
    return compiled_graph

# --- Execute the LangGraph workflow for a given alert request ---
def execute_ci_link_workflow(news_articles: List[NewsArticle]):
    print(f"[INFO] Executing CI Link workflow for request: {news_articles}")

    # Build the workflow graph
    graph = build_langgraph()

    # Initialize workflow state with the incoming alert request
    initial_state = CIWorkflowState(articles=news_articles)
    print("[INFO] Initialized workflow state.")

    # Create a unique thread ID for this run
    thread_id = str(uuid.uuid4())
    print(f"[INFO] Generated thread ID: {thread_id}")

    # Execute the graph workflow with the initial state
    print("[INFO] Invoking LangGraph...")
    result = graph.invoke(initial_state, config={"configurable": {"thread_id": thread_id}})
    print("[INFO] LangGraph execution completed.")

    # Initialize DB connection
    db = CIAlertDB()
    print("[INFO] Database connection opened.")

    # Insert extracted alerts into DB
    extracted_alerts = result.get("extracted_alerts", [])
    print(f"[INFO] Extracted {len(extracted_alerts)} alerts from workflow.")
    for alert in extracted_alerts:
        print(f"[INFO] Inserting alert into DB: {alert}")
        db.insert_alert(alert)

    # Close DB connection
    db.close()
    print("[INFO] Database connection closed.")

    # Return the workflow result
    print("[INFO] Returning workflow result.")
    return result
