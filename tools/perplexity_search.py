import os
import sys
from datetime import datetime, timezone, timedelta
from typing import List
import requests
import re
import json
import streamlit as st
from jinja2 import Template
from datetime import date

# Add project root to sys.path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../")))

from model.ci_workflow_state import NewsArticle, CIWorkflowState, AlertRequest
from db.prompt_db import get_prompt

prompt = """
Latest news about {company} {item} ({item_class}, {category}) around {date}, focusing on {event_type}. 
Include credible sources, risks, and strategic implications.
"""

def get_formatted_date():
    now = datetime.now()
    formatted_date = now.strftime("%B %d, %Y").replace(" 0", " ")
    return formatted_date

# ---------------------------
# Query building from AlertRequest
# ---------------------------

def build_jinja2_perplexity_prompt(alert_request: AlertRequest) -> str:
    """Render the template with dynamic values."""
    today = date.today().strftime("%Y-%m-%d")
    raw_prompt = get_prompt(name="search_ci_news")
    #print(raw_prompt)

    template = Template(raw_prompt.content)
    return template.render(
        topic=alert_request.topic,
        companies=", ".join(alert_request.companies) if alert_request.companies else "N/A",
        drugs=", ".join(alert_request.drug_names) if alert_request.drug_names else "N/A",
        indications=", ".join(alert_request.indications) if alert_request.indications else "N/A",
        trial_phases=", ".join(alert_request.trial_phases) if alert_request.trial_phases else "N/A",
        event_types=", ".join(alert_request.event_types) if alert_request.event_types else "N/A",
        domains=", ".join(alert_request.domains) if alert_request.domains else "N/A",
        classes=", ".join(alert_request.classes) if alert_request.classes else "N/A",
        regions=", ".join(alert_request.regions) if alert_request.regions else "N/A",
        today=today,
        max_results=alert_request.max_results or 10,
    )

def build_perplexity_prompt(alert_request: AlertRequest) -> str:
    parts = []

    # Topic is mandatory
    today = get_formatted_date()

    parts.append("""Avoid the same news articles in the response. Make sure every search results are unique article.
Remove same news published in different URL's, select only one from most trusted source.
Remove any duplicate article even though published in other news url.
Do not search for any financial report for the search, limit the search in medical.
                 """)

    parts.append(f"Search for news related to '{alert_request.topic}' published on {today}")

    # Companies as OR terms
    if alert_request.companies:
        companies_str = ", ".join(alert_request.companies)
        parts.append(f"Focus on companies {companies_str}")

    # Domains as source filters
    if alert_request.domains:
        domains_str = ", ".join(alert_request.domains)
        parts.append(f"From these sources or domains : {domains_str}")

    # Classes/tags to bias the search
    if alert_request.classes:
        classes_str = ", ".join(alert_request.classes)
        parts.append(f"focusing on categories : {classes_str}")

    if alert_request.drug_names:
        drugs = ", ".join(alert_request.drug_names)
        parts.append(f"Include drugs: {drugs}")
    
    if alert_request.indications:
        indications = ", ".join(alert_request.indications)
        parts.append(f"Include indications: {indications}")

    if alert_request.trial_phases:
        trial_phases = ", ".join(alert_request.trial_phases)
        parts.append(f"Highlight trial phases: {trial_phases}")

    if alert_request.event_types:
        event_types = ", ".join(alert_request.event_types)
        parts.append(f"Highlight event types: {event_types}")

    # Optional max_results is more an API param, less useful in prompt
    # but you can add it as a limit instruction:
    if alert_request.max_results:
        parts.append(f"limit results to {alert_request.max_results} items")

    # Combine into one prompt sentence
    prompt = ", ".join(parts) + "."

    return prompt

def is_url_valid(url: str, timeout: int = 5) -> bool:
    try:
        resp = requests.head(url, allow_redirects=True, timeout=timeout)
        return resp.status_code < 400
    except Exception:
        return False

# ---------------------------
# Perplexity AI integration
# ---------------------------

PERPLEXITY_API_URL = "https://api.perplexity.ai/chat/completions"
PERPLEXITY_API_KEY = st.secrets["PERPLEXITY_API_KEY"]

def is_today(published_at: str) -> bool:
    """
    Returns True if published_at (YYYY-MM-DD) matches today's date.
    """
    today_str = datetime.now().strftime('%Y-%m-%d')
    return published_at == today_str

def perplexity_news_search_from_alert(
    alert: AlertRequest,
    max_results: int = 20
) -> List[NewsArticle]:
    """
    Use Perplexity AI to search news based on AlertRequest.
    Filters for recency and valid URLs.
    """
    if not PERPLEXITY_API_KEY:
        raise ValueError("PERPLEXITY_API_KEY must be set in the environment.")

    today = get_formatted_date()

    system_prompt = f"""
You are a news search assistant.
Find {max_results} recent news articles (published on or after {today}) related to the query.
Return ONLY valid JSON in the following format (no explanations, no markdown, no code fences):

[
  {{
    "title": "Full headline of the article",
    "url": "https://...",
    "published_at": "YYYY-MM-DD",
    "source": "Publisher name",
    "summary": "2-3 sentence summary of the article"
  }}
]
    """

    user_prompt = build_jinja2_perplexity_prompt(alert_request=alert)
    #print(user_prompt)

    headers = {
        "Authorization": f"Bearer {PERPLEXITY_API_KEY}",
        "Content-Type": "application/json"
    }
    payload = {
        "model": "sonar-pro",
        "messages": [
            {"role": "system", "content": system_prompt.strip()},
            {"role": "user", "content": user_prompt},
        ],
        "max_tokens": 1200,
        "temperature": 0.0
    }

    resp = requests.post(PERPLEXITY_API_URL, headers=headers, json=payload)
    #print(resp)
    resp.raise_for_status()
    data = resp.json()
    #print(data)

    articles: List[NewsArticle] = []
    try:
        content = data.get("search_results")
        #print(content)
        #items = json.loads(content)
        for rank, item in enumerate(content, start=1):
            # print(item)
            link = item.get("url")
            if not link or not is_url_valid(link):
                continue
            pub = item.get("date", "")
            
            if is_today(published_at=pub):
                articles.append(
                    NewsArticle(
                        title=item.get("title", ""),
                        url=link,
                        published_at=pub,
                        source=item.get("source", ""),
                        summary=item.get("summary", ""),
                        company_mentions=[],
                        score=float(max_results - rank + 1)
                    )
                )
    except Exception as e:
        print("Error parsing Perplexity output:", e)

    # for article in articles:
    #     print("------------------")
    #     print(article)

    return articles

# ---------------------------
# LangGraph-compatible node
# ---------------------------

def perplexity_node(state: CIWorkflowState) -> CIWorkflowState:
    """
    Uses the first AlertRequest in state.alerts to run a search and add results.
    """
    if not state.alert_request:
        return state

    alert = state.alert_request
    results = perplexity_news_search_from_alert(alert, max_results=20)
    state.articles.extend(results)
    return state

