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

from model.ci_workflow_state import CIAlert
from db.ci_alert_db import CIAlertDB

# --- OpenAI API Key ---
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

def get_records():
    # --- Step 1: Download the file ---
    url = "https://www.accessdata.fda.gov/cder/ndcxls.zip"
    local_zip = "/tmp/ndcxls.zip"

    response = requests.get(url, stream=True)
    if response.status_code == 200:
        with open(local_zip, "wb") as f:
            f.write(response.content)
        print(f"✅ Downloaded zip file to {local_zip}")
    else:
        raise Exception(f"❌ Failed to download file: {response.status_code}")

    # --- Step 2: Unzip the file ---
    with zipfile.ZipFile(local_zip, 'r') as zip_ref:
        zip_ref.extractall("/tmp")
        print("✅ Extracted zip file to /tmp")

    # --- Step 3.1: Read as tab-delimited text (not real Excel) ---
    xls_path = os.path.join("/tmp", "product.xls")
    df = pd.read_csv(xls_path, sep="\t", dtype=str, encoding="latin1")
    print("✅ Loaded product file as tab-delimited text")

    # --- Step 3.2: Read as tab-delimited text (not real Excel) ---
    xls_path = os.path.join("/tmp", "package.xls")
    df_package = pd.read_csv(xls_path, sep="\t", dtype=str, encoding="latin1")
    print("✅ Loaded package file as tab-delimited text")

    # --- Step 4: Prepare filters ---
    today_str = datetime.today().strftime("%Y%m%d")

    df["STARTMARKETINGDATE"] = df["STARTMARKETINGDATE"].fillna("").astype(str).str.strip()
    df["MARKETINGCATEGORYNAME"] = df["MARKETINGCATEGORYNAME"].fillna("")

    # --- Step 5: Filter Data ---
    filtered_df = df[
        (df["STARTMARKETINGDATE"] == today_str) &
        (df["MARKETINGCATEGORYNAME"].str.startswith(("NDA", "ANDA")))
    ]

    print(f"✅ Found {len(filtered_df)} matching records for {today_str}")

    results = []

    if not filtered_df.empty:
        for idx, row in filtered_df.iterrows():
            results.append(f"""
                PRODUCTID: {row['PRODUCTID']}
                PRODUCTNDC: {row['PRODUCTNDC']}
                TYPE: {row['PRODUCTTYPENAME']}")
                BRAND: {row['PROPRIETARYNAME']} {row['PROPRIETARYNAMESUFFIX'] or ''}")
                GENERIC: {row['NONPROPRIETARYNAME']}")
                DOSAGE: {row['DOSAGEFORMNAME']} | ROUTE: {row['ROUTENAME']}")
                STRENGTH: {row['ACTIVE_NUMERATOR_STRENGTH']} {row['ACTIVE_INGRED_UNIT']}")
                APPLICATION#: {row['APPLICATIONNUMBER']}")
                LABELER: {row['LABELERNAME']}")
                STARTMARKETINGDATE: {row['STARTMARKETINGDATE']}")
                MARKETING CATEGORY: {row['MARKETINGCATEGORYNAME']}")
                DEA SCHEDULE: {row['DEASCHEDULE']}
            """)

    return results

# --- Function to generate CIAlert from NDC entry ---
def generate_cialert(ndc_entry: str) -> CIAlert:
    prompt = f"""
        You are a Competitive Intelligence assistant. Generate a JSON object following this schema:

        {CIAlert.schema_json(indent=2)}

        Input NDC entry:
        {ndc_entry}

        Requirements:
        - Read STARTMARKETINGDATE for date field in format YYYYMMDD abd convert that to format like 'August 20, 2025'.
        - Include descriptive FDA marketing category.
        - event_type should describe the type of regulatory/commercial event.
        - confidence_score should reflect reliability (0–10).
        - summary should be concise (2-3 sentences) with competitive insights.
        - alert_type must be "FDA".
        - Output only valid JSON matching the schema.
        - Expand the summary with more information. Also add Marketing catagory into summary.
        - Add tags and risk flags as well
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


# Initialize DB connection
db = CIAlertDB()
print("✅ Database connection opened.")

results = get_records()
print(results)

for rec in results:
    alert = generate_cialert(rec)
    print(alert)

    # Insert extracted alerts into DB
    db.insert_alert(alert)

# Close DB connection
db.close()
print("✅ Database connection closed.")
