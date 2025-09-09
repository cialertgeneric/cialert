import os
import sys
import re

# Add project root to sys.path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../")))

from typing import List
import json
import streamlit as st
import openai
from datetime import datetime

from model.ci_workflow_state import NewsArticle, CIWorkflowState, CIAlert

# --- API & Model Setup ---
openai.api_key = st.secrets["OPENAI_API_KEY"]
NEWSAPI_KEY = st.secrets["NEWSAPI_KEY"]
LLM_MODEL = st.secrets["LLM_MODEL"]

client = openai.OpenAI(api_key=openai.api_key)

CI_ALERT_PROMPT = """
You are a competitive intelligence analyst. Based on the following pharmaceutical news article, generate a Competitive Intelligence Alert.

### CIAlert JSON Schema
```json
[{{
  "company": "string",
  "item": "string",
  "item_class": "string",
  "category": "string",
  "event_type": ["string"],
  "confidence_score": "number",
  "summary": "string",
  "source": "string",
  "tags": ["string"],
  "risk_flags": ["string"],
  "is_critical": "boolean",
  "url": "string"
}}]

Article Information:

Article List with title, summary, url in each record:
{articles}


Instructions:
Use both the provided summary.
Remove any duplicate article even though published on other news url.
Output only a valid JSON object matching the schema above.
Read 'content' of the article and remove any article which is not published in last 48 hours.
Do not add extra commentary outside the JSON.
"""

def safe_parse_json(model_output: str):
    try:
        return json.loads(model_output)
    except json.JSONDecodeError:
        try:
            start = model_output.find("{")
            end = model_output.rfind("}") + 1
            if start != -1 and end != -1:
                return json.loads(model_output[start:end])
        except Exception:
            return None
    
        return None

def get_formatted_date():
    now = datetime.now()
    formatted_date = now.strftime("%B %d, %Y").replace(" 0", " ")
    return formatted_date

def clean_unicode(text):
    # Remove non-printable characters
    return re.sub(r'[\x00-\x1F\x7F]', '', text)

def create_ci_alerts(state: CIWorkflowState) -> CIWorkflowState:
    alerts: List[CIAlert] = []

    # for article in state.get("articles", []):
    #     summary = article.get("summary")
    #     contents = article.get("contents")
    #     title = article.get("title", "Untitled Article")

    #     if not summary or not contents:
    #         print(f"Skipping article '{title}' due to missing summary/contents")
    #         continue
        
    prompt_text = CI_ALERT_PROMPT.format(
        articles=state.articles
    )

    prompt_text = clean_unicode(prompt_text)

    #print(prompt_text)
        
    try:
        response = client.chat.completions.create(
            model=LLM_MODEL,
            messages=[
                {"role": "system", "content": "You generate pharmaceutical competitive intelligence alerts in strict JSON format."},
                {"role": "user", "content": prompt_text}
            ],
            temperature=0,
            max_tokens=15000,
            timeout=60
        )
        raw_output = response.choices[0].message.content.strip()
        #print(raw_output)
        #alert_data = safe_parse_json(raw_output)
        #print(alert_data)
        
        # if not alert_data:
        #     print(f"Invalid JSON for article '{title}': {raw_output}")
        #     continue
        
        # alerts.append(alert_data)

        raw_items = json.loads(raw_output.strip().removeprefix("```json").removesuffix("```").strip())

        # Convert to CIAlert objects
        
        for item in raw_items:
            alerts.append(
                CIAlert(
                    date=get_formatted_date(),
                    company=item["company"],
                    item=item["item"],
                    item_class=item["item_class"],
                    category=item["category"],
                    event_type=item["event_type"],
                    # Convert percentage to 0-10 scale
                    confidence_score=round(item["confidence_score"] / 10.0, 2),
                    summary=item["summary"],
                    source=item["source"],
                    tags=item.get("tags", []),
                    risk_flags=item.get("risk_flags", []),
                    is_critical=item.get("is_critical", False),
                    url=item.get("url"),
                    alert_type="Market"
                )
            )

    
    except Exception as e:
        print(f"Error creating alert for article: {e}")
        print(e)
        # continue

    return state.copy(update={"extracted_alerts": alerts})

