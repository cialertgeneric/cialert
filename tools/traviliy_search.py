import os
import sys

# Add project root to sys.path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../")))

import requests
import streamlit as st
from typing import List, Optional
from datetime import datetime
from tavily import TavilyClient

from model.ci_workflow_state import NewsArticle, CIWorkflowState  


def is_url_valid(url: str, timeout: int = 5) -> bool:
    """Check if a URL is valid and reachable."""
    try:
        resp = requests.head(url, allow_redirects=True, timeout=timeout)
        return resp.status_code < 400
    except requests.RequestException:
        return False


def tavily_news_search(
    query: str,
    days: int = 5,
    max_results: int = 30,
    exclude_domains: Optional[List[str]] = None,
    search_depth: str = "basic",
    topic: str = "news"
) -> List[NewsArticle]:
    """
    Tavily search for news articles, returning a list of NewsArticle objects.
    """
    api_key = st.secrets["TAVILY_API_KEY"]
    if not api_key:
        raise ValueError("TAVILY_API_KEY not set in environment variables")

    client = TavilyClient(api_key=api_key)

    response = client.search(
        query=query,
        search_depth=search_depth,
        topic=topic,
        max_results=max_results,
        include_raw_content=True,
        days=days,
        exclude_domains=exclude_domains or []
    )

    articles: List[NewsArticle] = []
    for r in response.get("results", []):
        url = r.get("url")
        if not url or not is_url_valid(url):
            continue

        # Parse published date
        pub_date_str = r.get("published_date")
        

        article = NewsArticle(
            title=r.get("title", ""),
            url=url,
            published_at=pub_date_str,
            source="tavily",
            summary=r.get("content", ""),
            company_mentions=[],  # to be filled later in workflow
            score=r.get("score", 0.0)
        )
        if article.score > 0.1:
            print("===========================")
            print(article)
            print("===========================")
        articles.append(article)

    return articles

tavily_news_search("FDA apprroed eye drops")
