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

from model.ci_workflow_state import CIAlert
from db.ci_alert_db import CIAlertDB

# --- OpenAI API Key ---
openai.api_key = st.secrets["OPENAI_API_KEY"]  # Make sure your key is set in environment

client = openai.OpenAI(api_key=openai.api_key)

def save_rows(rows, filename="assets/fda_rows.pkl"):
    with open(filename, "wb") as f:
        pickle.dump(rows, f)
    print(f"✅ Saved {len(rows)} rows to {filename}")

def load_rows(filename="assets/fda_rows.pkl"):
    with open(filename, "rb") as f:
        rows = pickle.load(f)
    print(f"✅ Loaded {len(rows)} rows from {filename}")
    return rows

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

# Step 1 - To retrieve the inforamtion from FDA website 
def fetch_fda_default_table():
    url = "https://www.accessdata.fda.gov/scripts/cder/daf/index.cfm?event=reportsSearch.process"

    headers = {
        "User-Agent": "Mozilla/5.0",
        "Content-Type": "application/x-www-form-urlencoded"
    }

    response = requests.post(url, headers=headers)
    response.raise_for_status()
    #print(response.text)

    soup = BeautifulSoup(response.text, "html.parser")

    # Look for the table with class 'resultsTable'
    table = soup.find("table")
    if not table:
        raise ValueError("No results table found.")

    # Extract the rows
    rows = []
    for tr in table.find_all("tr"):
        cells = tr.find_all(["th", "td"])

        row = [cell.get_text("%", strip=True) for cell in cells]
        if row:
            rows.append(row)

    return rows

# Step 2.1 Getting details on the drug approval 
def get_application_details(drug_name, appl_no):
    url = f"https://www.accessdata.fda.gov/scripts/cder/daf/index.cfm?event=overview.process&ApplNo={appl_no}"

    headers = {
        "User-Agent": "Mozilla/5.0",
        "Content-Type": "application/x-www-form-urlencoded"
    }

    response = requests.post(url, headers=headers)
    response.raise_for_status()
    #print(response.text)

    soup = BeautifulSoup(response.text, "html.parser")

    # Look for the table with class 'resultsTable'
    table = soup.find("table")
    if not table:
        raise ValueError("No results table found.")

    # Extract the rows
    rows = []
    dosage = ""
    strengths = []

    for tr in table.find_all("tr"):
        cells = tr.find_all(["th", "td"])

        row = [cell.get_text("%", strip=True) for cell in cells]
        if drug_name in row:
            strengths.append(row[2].lower())
            dosage = row[3].lower()

    return (strengths, dosage)

# Step 2 - Process all the recocrds received from FDA site on approvals 
def get_records():
    data = []
    try:
        table_data = fetch_fda_default_table()
        
        for row in table_data:
            print(row)
            data.append(row)
    except Exception as e:
        print("Error:", e)

    headers = data[0]
    rows = data[1:]

    # Create DataFrame
    df = pd.DataFrame(rows, columns=headers)
    df[['Drug Name Cleaned', 'Approval Type']] = df['Drug Name'].str.split('%', n=1, expand=True)

    # Optional: strip extra spaces
    df['Drug Name Cleaned'] = df['Drug Name Cleaned'].str.strip()
    df['Approval Type'] = df['Approval Type'].str.replace('%', '')
    # Drop original 'Drug Name' column
    df = df.drop(columns=['Drug Name'])

    # Rename 'Drug Name Cleaned' back to 'Drug Name'
    df = df.rename(columns={'Drug Name Cleaned': 'Drug Name'})
    df = df[df['Submission Classification%*'].str.strip().str.lower() != 'labeling']

    results = []

    if not df.empty:
        for idx, row in df.iterrows():
            strength, dosage = get_application_details(row["Drug Name"], row["Approval Type"].split("#")[1])

            dos = dosage.split(";")
            if (len(dos) > 1):
                dosage = f"{dos[1]} {dos[0]}"

            topic = f"""
                APPROVAL DATE: {row['Approval Date']}
                DRUG NAME: {row['Drug Name']}
                APPROVAL TYPE: {row['Approval Type']}
                SUBMISSION: {row['Submission']}
                ACTIVE INGREDIENTS: {row['Active Ingredients']}
                COMPANY: {row['Company']}
                SUBMISSION CLASSIFICATION: {row['Submission Classification%*']}
                SUBMISSION STATUS: {row['Submission Status']}
                STRENGTH: {strength}
                DOSAGE: {dosage}
                SITE URL: https://www.accessdata.fda.gov/scripts/cder/daf/index.cfm?event=overview.process&ApplNo={row["Approval Type"].split("#")[1]}
            """
            print("Topic:\n", topic)
            results.append(topic)
            
            
    save_rows(results)

    return results


# --- Function to generate CIAlert from NDC entry ---
def generate_cialert(ndc_entry: str) -> CIAlert:
    prompt = f"""
        You are a Competitive Intelligence assistant. Generate a JSON object following this schema:

        {CIAlert.schema_json(indent=2)}

        Input NDC entry:
        {ndc_entry}

        Requirements:
        - Read APPROVAL DATE for date field which formatted as MM/DD/YYYY and convert that to format like 'August 20, 2025'.
        - event_type should describe the type of FDA Approval or Tentative Approval
        - confidence_score should reflect reliability (0–10).
        - alert_type must be "FDA".
        - Output only valid JSON matching the schema.
        - Use the format to produce summary "[Company] received FDA [BLA]/ ANDA] / [NDA] approval / tentative approval for [Drug Name]([Active Ingredients] [Strengh] [Dosage]) on [date]"
        - Add tags and risk flags as well
        - Add source as "FDA"
        - Update event_type with format "FDA [NDA/ANDA/BLA] Approval"
        - Format the summary in correct sentence formation
        - Read SUBMISSION value with SUPPL-18 as 18th supplementary approval
        - Add following into summary if applicable, When supplementary / subsequent approval use SUBMISSION, then just specify that it is a “supplementary nth approval” and maybe also mention that it is the 15th / 55th / 21st/ 11th etc. supplement approval. 
        - Add into summary If there is a mention under submission classification, include that too e.g. efficacy, CMC or REMS
        - Read url from SITE URL 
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

    results = []
    if not skip_fetch:
        results = get_records()
    else:
        results = load_rows()

    print(results)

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
