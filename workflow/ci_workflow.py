import sys
import os

# Add project root to sys.path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../")))

import openai
import json
from langchain_core.runnables import RunnableLambda
from model.ci_workflow_state import NewsArticle, CIWorkflowState, AlertRequest
import streamlit as st
from langgraph.checkpoint.memory import InMemorySaver
import uuid
from typing import List, Optional
from langgraph.graph import StateGraph
from tools.serpapi_search import serpapi_node
from tools.summarize_articles import summarize_pharma_articles
from tools.perplexity_search import perplexity_node
from tools.ci_alerts import create_ci_alerts
from db.ci_alert_db import CIAlertDB

def build_langgraph():
    g = StateGraph(state_schema=CIWorkflowState)

    g.add_node("search", perplexity_node)
    g.add_node("summarize", summarize_pharma_articles)
    g.add_node("cialert", create_ci_alerts)
    g.add_edge("search", "summarize")
    g.add_edge("summarize", "cialert")
    g.set_entry_point("search")
    g.set_finish_point("cialert")

    return g.compile(checkpointer=InMemorySaver(), name="ci_graph")

def execute_ci_workflow(alert_request: AlertRequest):
    graph = build_langgraph()
    # initial_state = CIWorkflowState(search_query=["Obesity drug", "Pfizer, Johnson & Johnson, Roche, Novartis, Merck & Co., Sanofi, GlaxoSmithKline, AstraZeneca, AbbVie, Bristol-Myers Squibb, Eli Lilly, Bayer, Gilead Sciences, Amgen, Moderna, Takeda, Novo Nordisk, Biogen, Regeneron Pharmaceuticals, CSL Limited"])
    # req = AlertRequest(
    #     topic="fibrosis bronchiectasis",
    #     companies=["Insmed", "Bristol-Myers Squibb"],
    #     #domains=["fda.gov", "clinicaltrials.gov"],
    #     #classes=["pharma", "trial"],
    #     max_results=20
    # )
    initial_state = CIWorkflowState(alert_request=alert_request)
    thread_id = str(uuid.uuid4())
    result = graph.invoke(initial_state, config={"configurable": {"thread_id": thread_id}})
    db = CIAlertDB()
    print("--------##########--------------")
    for alert in result.get("extracted_alerts", []):
        print("#################")
        print(alert)
        print("-----------------")
        db.insert_alert(alert)

    db.close()

