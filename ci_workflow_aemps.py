import os
import json
from datetime import date, datetime
from typing import List, Optional
from pydantic import BaseModel, Field
import openai
import streamlit as st
import requests
import zipfile
import pandas as pd
import re
from bs4 import BeautifulSoup
import pickle
import argparse
from io import BytesIO
import html2text

from model.ci_workflow_state import CIAlert
from db.ci_alert_db import CIAlertDB

# from tools.crawl_sites import crawlurls

site_url = 'https://cima.aemps.es/cima/rest/medicamentos?cargaprincipiosactivos=true&nuevos=10&estados=1'

openai.api_key = st.secrets["OPENAI_API_KEY"]  # Make sure your key is set in environment

client = openai.OpenAI(api_key=openai.api_key)

def parse_openai_json(text: str):
    """
    Remove Markdown code fences if present and parse JSON.
    """
    # Remove ```json or ``` at start and ``` at end
    text = re.sub(r"^```json", "", text, flags=re.MULTILINE)
    text = re.sub(r"^```", "", text, flags=re.MULTILINE)
    text = re.sub(r"```$", "", text, flags=re.MULTILINE)
    text = text.strip()
    
    return json.loads(text)

def get_aemps_data():
    response = requests.get(site_url)
    response.raise_for_status()
    print(response.text)

    data = json.loads(response.text)
    final_text = []

    if "resultados" in data:
        for r in data["resultados"]:
            ms = r["estado"]["aut"]
            ms = ms / 1000  

            date_str = datetime.utcfromtimestamp(ms).strftime("%B %d, %Y")
            r["estado"]["aut"] = date_str
            final_text.append(r)

    
    return json.dumps(final_text)


def generate_cialert(input_data: str) -> CIAlert:
    prompt = f"""
        You are a Competitive Intelligence (CI) analyst.  

        Input: This is the Spain regulatory news in Spanish language in well formed way.
        
        {input_data}

        Generate only list of JSON object following this schema, do not add amy other inforamtion or chars beyond json list
        
        {CIAlert.schema_json(indent=2)}

        Requirements for the CIAlert:
            - `date`: reformat the date example 'September 10, 2025'.
            - `company`: Use the authorisation holder or company.
            - `item`: Medicine name.
            - `item_class`: Always "Medicine".
            - `event_type`: as "AEMPS Market Authorization".
            - `confidence_score`: Rate 0–10 based on strategic impact to the company or market.
            - `summary`: 2–4 concise sentences for executives, highlighting therapeutic relevance, competitive insight, dosage inforamtion and market impact. Read site contents field do perform summary. Include Medicine dosage like this example "Romvimza will be available as 14 mg, 20 mg and 30 mg hard capsules." 
            - `source`: "AEMPS CIMA Medicine Center".
            - `tags`: Include disease area, therapeutic area, or market keywords.
            - `risk_flags`: highlight potential regulatory or market risks.
            - `is_critical`: True if the update represents a high-impact change.
            - `url`: The url field.
            - `alert_type`: "AEMPS".
            - `site_contents`: As information on the medicine.
    """

    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[
            {"role": "user", "content": prompt}
        ],
        temperature=0,
        max_tokens=12000
    )

    # Extract text content
    text_response = response.choices[0].message.content.strip()

    # Parse JSON
    try:
        print(text_response)
        alert_data = parse_openai_json(text_response)
        return alert_data
    except json.JSONDecodeError:
        raise ValueError(f"Failed to parse JSON from OpenAI response:\n{text_response}")

#################################### Main Starts here ######################################

aemps_data = get_aemps_data()

results = generate_cialert(aemps_data)

db = CIAlertDB()
print("✅ Database connection opened.")

for result in results:
    print("Inserting record: ", result)

    db.insert_alert(CIAlert(**result))

# Close DB connection
db.close()
print("✅ Database connection closed.")
