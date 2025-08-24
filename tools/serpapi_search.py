import os
import sys

# Add project root to sys.path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../")))

from datetime import datetime, timezone, timedelta
from typing import List, Optional
import requests
from serpapi import GoogleSearch
import streamlit as st
import re

from model.ci_workflow_state import NewsArticle, CIWorkflowState  

def parse_published_at(published_at):
    now_utc = datetime.now(timezone.utc)

    # Case 1: Relative time like '2 hours ago'
    rel_match = re.match(r"(\d+)\s+(minute|hour|day)s?\s+ago", published_at.lower())
    if rel_match:
        qty = int(rel_match.group(1))
        unit = rel_match.group(2)
        if unit == "minute":
            pub_time = now_utc - timedelta(minutes=qty)
        elif unit == "hour":
            pub_time = now_utc - timedelta(hours=qty)
        elif unit == "day":
            pub_time = now_utc - timedelta(days=qty)
        return pub_time

    # Case 2: Absolute UTC date like '08/08/2025, 07:43 PM, +0000 UTC'
    try:
        pub_time = datetime.strptime(published_at, "%m/%d/%Y, %I:%M %p, +0000 UTC")
        pub_time = pub_time.replace(tzinfo=timezone.utc)
        return pub_time
    except ValueError:
        return None

def is_published_in_timewindow(published_at: str, days: int = 1) -> bool:

    pub_time = parse_published_at(published_at)
    if not pub_time:
        return False
    now_utc = datetime.now(timezone.utc)

    return now_utc - pub_time <= timedelta(days)

def is_url_valid(url: str, timeout: int = 5) -> bool:
    """Check if a URL is reachable."""
    try:
        resp = requests.head(url, allow_redirects=True, timeout=timeout)
        return resp.status_code < 400
    except Exception:
        return False

def build_and_query(keywords: list[str]) -> str:
    """
    Build a Google query string that enforces all keywords (AND logic),
    while supporting comma-separated words within each keyword as OR logic.
    Example:
        ["Pfizer,BioNTech", "vaccine", "FDA"] → '("Pfizer" OR "BioNTech") AND "vaccine" AND "FDA"'
    """
    query_parts = []
    for kw_group in keywords:
        # Split by comma and trim spaces
        words = [w.strip() for w in kw_group.split(",") if w.strip()]
        if len(words) > 1:
            part = "(" + " OR ".join(f'"{w}"' for w in words) + ")"
        else:
            part = f'"{words[0]}"'
        query_parts.append(part)
    return " AND ".join(query_parts)

def serpapi_news_search(
    keywords: List[str],
    max_results: int = 20,
    api_key: Optional[str] = None
) -> List[NewsArticle]:
    """
    Search Google News using SerpAPI and return NewsArticle objects for today's results.
    Only includes results where all keywords appear in the query (AND rule).
    """
    api_key = st.secrets["SERPAPI_KEY"]
    if not api_key:
        raise ValueError("SERPAPI_KEY must be set in environment or passed in.")

    query = build_and_query(keywords)
    print(query)

    params = {
        "engine": "google_news",   # Only Google News
        "q": query,                # Enforce AND rule
        "api_key": api_key,
        "num": max_results,
        "tbs": "qdr:d",            # Last 24 hours
        # "tbm": "nws",
    }

    search = GoogleSearch(params)
    results = search.get_dict()

    articles: List[NewsArticle] = []
    for rank, item in enumerate(results.get("news_results", []), start=1):
        link = item.get("link")
        if not link or not is_url_valid(link):
            continue

        published_str = item.get("date")

        if not is_published_in_timewindow(published_at=published_str, days=1):
            continue
               
        articles.append(
            NewsArticle(
                title=item.get("title", ""),
                url=link,
                published_at=published_str,
                source=item.get("source", {}).get("name", "unknown"),
                summary=item.get("snippet", ""),
                company_mentions=[],  # Fill in later in pipeline
                score=float(max_results - rank + 1)  # Higher score for top results
            )
        )

    return articles


def serpapi_node(state: CIWorkflowState) -> CIWorkflowState:
    """
    LangGraph-compatible node for SerpAPI Google News search.
    Uses AND rule for multiple keywords.
    """
    if not state.search_query:
        return state

    # Split search_query string into keywords
    # keywords = [kw.strip() for kw in state.search_query.split(",") if kw.strip()]
    results = serpapi_news_search(keywords=state.search_query, max_results=20)
    state.articles.extend(results)
    return state

    
