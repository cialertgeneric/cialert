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
from tools.ci_report_pdf import markdown_to_pdf

from langgraph.graph import StateGraph, END
import openai
from langgraph.checkpoint.memory import InMemorySaver
from bs4 import BeautifulSoup

# --- API & Model Setup ---
openai.api_key = st.secrets["OPENAI_API_KEY"]
NEWSAPI_KEY = st.secrets["NEWSAPI_KEY"]
LLM_MODEL = st.secrets["LLM_MODEL"]

client = openai.OpenAI(api_key=openai.api_key)

system_refinement_report_prompt = """
You are an expert Competitive Intelligence (CI) analyst.
I will provide you with a CI report. Your task is to refine it based on the following rules:

1. Strategic Impact:
   - Reframe in a more balanced and neutral tone.
   - Avoid overstating competitor impact (e.g., instead of "redefine standard care," use "may influence treatment approaches").
   - Highlight both risks and opportunities without exaggeration.

2. Implications & Next Steps:
   - Remove open-ended questions.
   - Replace with structured, action-oriented next steps.
   - Show how the CI team/manager/director will work with client stakeholders (e.g., Brand, Medical, Access teams).
   - Keep recommendations flexible until client context is added.
   - Use "CI agency" instead of company-specific branding (e.g., replace “INOVIS”).

3. Client-Centric Adjustments:
   - Add context placeholders to indicate where client-specific details (product name, strategy, etc.) should be inserted.
   - Maintain a tone of partnership and support, rather than directive.

4. General:
   - Preserve original structure and factual accuracy of the report.
   - Make the report professional, polished, and client-ready.

INPUT REPORT:
{ci_report}

OUTPUT:
- A revised version of the report with updated "Strategic Impact" and "Implications & Next Steps" sections.
- Ensure language is neutral, client-centric, and action-oriented.
- Do not add any open eneded suggestion, context placeholders
"""
    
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

    # Step 1: Crawl alerts and Inovis site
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

        # Crawl Inovis KB
        try:
            inovis_page = extract_article_text("https://inovis.global/INOVIS-competitive-intelligence-services.html#competitor-investigation")
            inovis_kb = inovis_page if inovis_page and inovis_page else ""
        except Exception as e:
            inovis_kb = f"Failed to crawl Inovis site: {str(e)}"

        return state.copy(update={"crawled_articles": article_contents, "inovis_kb": inovis_kb})

    # Step 2: Build prompt
    def build_prompt(state: AlertSummaryConfig) -> AlertSummaryConfig:
        # Join crawled article text
        articles_text = "\n\n".join(state.crawled_articles) if state.crawled_articles else ""
        kb_text = state.inovis_kb or "No KB content available."
        news_text = state.selected_alerts[0].get('summary')

        # Replace placeholders in prompt_text
        raw_prompt = state.prompt_text
        final_prompt = (
            raw_prompt
            .replace("{news_text}", news_text)
            .replace("{inovis_kb}", kb_text)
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
        raw_prompt = system_refinement_report_prompt
        final_prompt = (
            raw_prompt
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

        return state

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

