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
import time

from model.ci_workflow_state import CIAlert
from db.ci_alert_db import CIAlertDB

# --- OpenAI API Key ---
openai.api_key = st.secrets["OPENAI_API_KEY"]  # Make sure your key is set in environment

client = openai.OpenAI(api_key=openai.api_key)

EMA_PAGE = "https://www.ema.europa.eu/en/medicines/download-medicine-data"

def get_latest_ema_excel():
    # Fetch EMA page
    resp = requests.get(EMA_PAGE)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    # Find link for "Human medicines data"
    link = None
    for a in soup.find_all("a", href=True):
        #print(a)
        href = a["href"]
        if href.endswith("medicines-output-medicines-report_en.xlsx"):
            link = href
            break

    if not link:
        raise ValueError("Could not find Human medicines Excel link on EMA page")

    # Some links may be relative
    if link.startswith("/"):
        link = "https://www.ema.europa.eu" + link

    return link

def download_ema_excel(url: str, skiprows=8):
    """Download Excel and load into Pandas DataFrame."""
    resp = requests.get(url)
    resp.raise_for_status()
    try:
        df = pd.read_excel(BytesIO(resp.content), dtype=str, engine="openpyxl", skiprows=skiprows)
    except ImportError:
        raise ImportError("You need to install openpyxl: pip install openpyxl")
    return df

def filter_by_month_year(df: pd.DataFrame, year: int, month: int):
    """Filter DataFrame by month and year, assuming DD/MM/YYYY format."""
    # Detect a date column
    date_col = next((c for c in df.columns if "last updated date" in c.lower()), None)
    if not date_col:
        raise ValueError("No date column found in EMA dataset")
    
    # Convert to datetime with dayfirst=True
    df[date_col] = pd.to_datetime(df[date_col], errors="coerce", dayfirst=True)
    
    # Filter for specified month/year/day
    
    df_filtered = df[(df[date_col].dt.year == year) & (df[date_col].dt.month == month)]

    
    df_filtered = df_filtered[(df_filtered["Category"] == "Human")] 
    df_filtered = df_filtered[(df_filtered["Medicine status"] != "Withdrawn")] 
    df_filtered = df_filtered[(df_filtered["Opinion status"] != "Negative")] 
    df_filtered = df_filtered[
        (df_filtered["Medicine status"] == "Authorised") |
        ((df_filtered["Opinion status"] == "Positive") & (df_filtered["Medicine status"] == "Opinion"))
    ]

    return df_filtered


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



def get_records():

    # ---- Run workflow ----
    excel_url = get_latest_ema_excel()
    print("Downloading EMA file:", excel_url)

    df = download_ema_excel(excel_url)

    df = filter_by_month_year(df, 2026, 2)

    results = []

    if not df.empty:
        for idx, row in df.iterrows():
            topic = f"""
            PRODUCT NAME: {row['Name of medicine']}
            CATEGORY: {row['Category']}
            EMA PRODUCT #: {row['EMA product number']}
            MEDICINE STATUS: {row['Medicine status']}
            OPINION STATUS: {row['Opinion status']}
            THERAPEUTIC INDICATION: {row['Therapeutic indication']}
            ACTIVE INGREDIENT: {row['Active substance']}
            INTERNATIONAL NON-PROPRIETARY NAME (INN): {row['International non-proprietary name (INN) / common name']}
            PHARMACOTHERAPEUTIC GROUP (HUMAN): {row['Pharmacotherapeutic group\n(human)']}
            ATC CODE (HUMAN): {row['ATC code (human)']}
            COMPANY / APPLICANT: {row['Marketing authorisation developer / applicant / holder']}
            MARKETING AUTHORISATION DATE: {row['Marketing authorisation date']}
            EUROPEAN COMMISSION DECISION DATE: {row['European Commission decision date']}
            FIRST PUBLISHED: {row['First published date']}
            LAST UPDATED: {row['Last updated date']}
            MEDICINE URL: {row['Medicine URL']}
            """

            print("Topic:\n", topic)
            results.append(topic)
            
            
    # save_rows(results)

    return results


# --- Function to generate CIAlert from NDC entry ---
def generate_cialert(record: str) -> CIAlert:
    prompt = f"""
        You are an assistant that generates competitive intelligence (CI) alerts in JSON format. 
        The output must strictly follow the CIAlert schema below:

        CIAlert schema:
        {CIAlert.schema_json(indent=2)}

        Input:
        {record}   # replace with the EMA dataset row (e.g., dict or JSON for Hexyon)

        Task:
        1. Read the input medicine record.  
        2. Generate a CIAlert JSON object that fills all required fields.  
        - Read LAST UPDATED DATE for date field which formatted as DD/MM/YYYY and convert that to format like 'August 20, 2025'. 
        - company: Marketing authorisation holder  
        - item: Name of medicine, include formulation if available  
        - item_class: Use "Human Prescription Vaccine" or "Human Prescription Drug" or similar based on record  
        - category: Use the EMA medicine status (e.g., "EMA Authorised Medicine")  
        - event_type: List of event types (e.g., ["European Commission Decision", "Product Information Update"])  
        - confidence_score: Float between 0 and 10 (higher if data is official and clear)  
        - summary: 2–4 sentence concise summary of the medicine, its use, and the latest regulatory action  
        - source: "EMA EPAR"  
        - version: always 1  
        - tags: list of useful keywords (e.g., medicine name, company, therapy area, EMA)  
        - risk_flags: List of 1–3 possible strategic risks (e.g., "Competitive vaccine market")  
        - is_critical: True if the medicine is novel/strategic or has major update, False if routine update  
        - url: use the "Medicine URL" from the dataset  
        - alert_type: always "EMA"

        3. Output **only valid JSON** — no markdown, no commentary, no code fences.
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
        return CIAlert(**alert_data)
    except json.JSONDecodeError:
        raise ValueError(f"Failed to parse JSON from OpenAI response:\n{text_response}")

def main(skip_fetch=False):
    # Initialize DB connection
    db = CIAlertDB()
    print("✅ Database connection opened.")

    results = get_records()

    alist = []
    for rec in results:
        alert = generate_cialert(rec)
        alist.append(alert)
        #print(alert)

        # Insert extracted alerts into DB
        db.insert_alert(alert)

    # Close DB connection
    db.close()
    print("✅ Database connection closed.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="FDA table fetcher with optional cache.")
    parser.add_argument('--skip-fetch', action='store_true', help='Skip fetching FDA site and load from local file')
    args = parser.parse_args()

    main(skip_fetch=args.skip_fetch)
