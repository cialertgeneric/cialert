import os
import sys

# Add project root to sys.path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../")))

import requests
from bs4 import BeautifulSoup
import streamlit as st
import openai

from model.ci_workflow_state import NewsArticle, CIWorkflowState  

# --- API & Model Setup ---
openai.api_key = st.secrets["OPENAI_API_KEY"]
NEWSAPI_KEY = st.secrets["NEWSAPI_KEY"]
LLM_MODEL = st.secrets["LLM_MODEL"]

client = openai.OpenAI(api_key=openai.api_key)

summary_prompt = (
    "You are expert in summarizing a news article in very concise wording"
)

summary_title_prompt = (
    "Extract the article title"
)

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

def summarize_pharma_articles(state: CIWorkflowState) -> CIWorkflowState:

    def summarize_article(article_url: str, article_state: NewsArticle) -> NewsArticle:
        article_text = extract_article_text(article_url)
        if article_text.startswith("Error"):
            # Return original article with error in summary
            return article_state.copy(update={"summary": article_text})
        res = client.chat.completions.create(
            model=LLM_MODEL,
            messages=[
                {"role": "system", "content": summary_prompt},
                {"role": "user", "content": 
                    f"""Summarize the article in 4-5 sentences, emphasizing the key themes and strategic competitive insights. 
                    Focus on the most relevant ideas that highlight potential opportunities, risks, or market dynamics. 
                    Write clearly in plain English without using special characters.
                    Inputs:
                    - Article: {article_text}
                    - URL: {article_url}
                    """
                }
            ],
            temperature=0,
            max_tokens=12000
        )
        summary = res.choices[0].message.content.strip()
        #return article_state.copy(update={"summary": summary})
        return article_state.copy(update={"summary": summary, "contents": article_text})

    def summarize_title(article_url: str, article_state: NewsArticle) -> NewsArticle:      
        res = client.chat.completions.create(
            model=LLM_MODEL,
            messages=[
                {"role": "system", "content": summary_title_prompt},
                {"role": "user", "content": f"Article:\n{article_state.contents}\n\nURL: {article_url}"}
            ],
            temperature=0,
            max_tokens=12000
        )
        title = res.choices[0].message.content.strip()
        return article_state.copy(update={"title": title})

    if not state.articles:
        return state

    updated_articles = []
    for article in state.articles:
        art = summarize_article(article.url, article)
        art = summarize_title(article_url=article.url, article_state=art)
        updated_articles.append(art)

    return state.copy(update={"articles": updated_articles})

