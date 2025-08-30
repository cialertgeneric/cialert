import streamlit as st
from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import datetime
import requests

import sys
import os
import uuid

# Add project root to sys.path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../")))

from model.ci_workflow_state import AlertSummaryConfig, AlertRequest, CIAlert, NewsArticle, CIReportRecord
from db.ci_report_store import add_report
from db.prompt_db import get_prompt
from tools.ci_report_pdf import markdown_to_pdf

from langgraph.graph import StateGraph, END
import openai
from langgraph.checkpoint.memory import InMemorySaver
from bs4 import BeautifulSoup
from util.rag_utils import add_document, retrieve, delete_document, collection, list_documents, get_full_knowledge_base

# --- API & Model Setup ---
openai.api_key = st.secrets["OPENAI_API_KEY"]
NEWSAPI_KEY = st.secrets["NEWSAPI_KEY"]
LLM_MODEL = st.secrets["LLM_MODEL"]

client = openai.OpenAI(api_key=openai.api_key)
    
# -----------------------
# LANGGRAPH WORKFLOW
# -----------------------
def build_workflow():
    graph = StateGraph(state_schema=AlertSummaryConfig)

    def extract_article_text(url: str) -> str:
        print(f"extract_article_text {url}")
        try:
            r = requests.get(url, timeout=10)
            #print(r)
            soup = BeautifulSoup(r.text, "html.parser")
            #print(soup)
            for tag in soup(["script", "style"]):
                tag.decompose()
            return "\n".join(p.get_text() for p in soup.find_all("p")).strip()
        except Exception as e:
            return f"Error extracting content: {e}"

    # Step 1: Crawl alerts and Stored KB
    def crawl_sources(state: AlertSummaryConfig) -> AlertSummaryConfig:
        # Crawl each alert URL
        article_contents = []
        for alert in state.selected_alerts:
            try:
                page = extract_article_text(alert.get('url'))
                article_contents.append(
                    f"### {alert.get('item')}\n\n{page if page and page else ''}"
                )
            except Exception as e:
                article_contents.append(f"### {alert.get('item')}\n\nFailed to crawl: {str(e)}")

        # Retrieve Stored KB
        # try:
        #     stored_page = extract_article_text("https://inovis.global/INOVIS-competitive-intelligence-services.html#competitor-investigation")
        #     stored_kb = stored_page if stored_page and stored_page else ""
        # except Exception as e:
        #     stored_kb = f"Failed to get knowledge from store: {str(e)}"

        stored_kb = get_full_knowledge_base()

        return state.copy(update={"crawled_articles": article_contents, "stored_kb": stored_kb})

    # Step 2: Build prompt
    def build_prompt(state: AlertSummaryConfig) -> AlertSummaryConfig:
        # Join crawled article text
        articles_text = "\n\n".join(state.crawled_articles) if state.crawled_articles else ""
        kb_text = state.stored_kb or "No KB content available."
        news_text = state.selected_alerts[0].get('summary')
        custom_text = state.custom_kb

        # Replace placeholders in prompt_text
        raw_prompt = state.prompt_text
        final_prompt = (
            raw_prompt
            .replace("{news_text}", news_text)
            .replace("{stored_kb}", kb_text)
            .replace("{custom_kb}", custom_text)
            .replace("{supporting_materials}", articles_text)
        )

        return state.copy(update={"prompt_text": final_prompt})

    # Step 3: Run LLM
    def run_llm(state: AlertSummaryConfig) -> AlertSummaryConfig:
        
        response = client.chat.completions.create(
            model=LLM_MODEL,
            messages=[
                {"role": "system", "content": "You are compeyetive intelligence report generator executive"},
                {"role": "user", "content": state.prompt_text}
            ],
            temperature=0,
            max_tokens=10000,
        )

        print(response)

        raw_output = response.choices[0].message.content.strip()

        return state.copy(update={"report_text": raw_output})

    # Step 4: Build prompt
    def build_refine_prompt(state: AlertSummaryConfig) -> AlertSummaryConfig:
        # Join crawled article text
        ci_report = state.report_text

        # Replace placeholders in prompt_text
        #raw_prompt = system_refinement_report_prompt
        raw_prompt = get_prompt(name="refine_ci_report")
        final_prompt = (
            raw_prompt.content
            .replace("{ci_report}", ci_report)
        )

        return state.copy(update={"refine_prompt": final_prompt})

    # Step 5: Run refinement
    def run_refinement(state: AlertSummaryConfig) -> AlertSummaryConfig:
        
        response = client.chat.completions.create(
            model=LLM_MODEL,
            messages=[
                {"role": "system", "content": "You are compeyetive intelligence report generator executive"},
                {"role": "user", "content": state.refine_prompt}
            ],
            temperature=0,
            max_tokens=10000,
        )

        print(response)

        raw_output = response.choices[0].message.content.strip()

        return state.copy(update={"report_text": raw_output})

    # Step 6: Run report
    def build_report_data(state: AlertSummaryConfig) -> AlertSummaryConfig:
        
        time = datetime.now().strftime("%Y-%m-%d-%H-%M")

        alert = state.selected_alerts[0]
        company = alert.get("company")
        item = alert.get("item")
        item_class = alert.get("item_class", "N/A")
        
        pdf_path = f"data/ci-report-{state.selected_alerts[0].get('company').replace(" ", "-")}-{time}.pdf"

        markdown_to_pdf(state.report_text, pdf_path)

        # Save record to DB
        record = CIReportRecord(
            company=company,
            item=item,
            item_class=item_class,
            generated_time=datetime.now(),
            report_pdf_link=pdf_path
        )
        add_report(record)

        return state.copy(update={"report_pdf_link": pdf_path})

    # Add nodes
    graph.add_node("crawl_sources", crawl_sources)
    graph.add_node("build_prompt", build_prompt)
    graph.add_node("run_llm", run_llm)
    graph.add_node("build_refine_prompt", build_refine_prompt)
    graph.add_node("run_refinement", run_refinement)
    graph.add_node("build_report_data", build_report_data)

    graph.set_entry_point("crawl_sources")
    graph.add_edge("crawl_sources", "build_prompt")
    graph.add_edge("build_prompt", "run_llm")
    graph.add_edge("run_llm", "build_refine_prompt")
    graph.add_edge("build_refine_prompt", "run_refinement")
    graph.add_edge("run_refinement", "build_report_data")
    graph.add_edge("build_report_data", END)
    

    return graph.compile(checkpointer=InMemorySaver(), name="ci_alert_report_graph")

def execute_ci_report_workflow(alert_summary_config: AlertSummaryConfig):
    graph = build_workflow()

    initial_state = alert_summary_config
    thread_id = str(uuid.uuid4())
    result = graph.invoke(initial_state, config={"configurable": {"thread_id": thread_id}})
    print("--------##########--------------")
    print(result)

    return result

