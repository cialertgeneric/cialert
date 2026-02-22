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

#site_url = 'https://www.ema.europa.eu/en/news'
site_url = 'https://www.ema.europa.eu/en/committees/committee-medicinal-products-human-use-chmp'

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

def get_chmp_site_list(search_text: str, month: str):
    headers = {
        "User-Agent": "Mozilla/5.0",
        "Content-Type": "application/x-www-form-urlencoded"
    }

    response = requests.post(site_url, headers=headers)
    response.raise_for_status()
    #print(response.text)

    soup = BeautifulSoup(response.text, "html.parser")

    divs = soup.find_all("div")
    
    matches = []
    for div in divs:
        text = div.get_text(strip=True)
        if text and search_text.lower() in text.lower():
            links = [a["href"] for a in div.find_all("a", href=True)]
            for link in links:
                print(link)
                if link.startswith("/en/news/meeting-highlights-committee-medicinal-products-human-use") and link not in matches and link.find(month) != -1:
                    matches.append(link)
    
    return matches

import requests
from requests.exceptions import ConnectionError, HTTPError, Timeout

def url_exists(url):
    """
    Checks if a URL exists and is reachable using a HEAD request.
    Returns True for success (2xx status codes) or redirection (3xx status codes).
    """
    try:
        # Use HEAD request to avoid downloading the full content
        response = requests.head(url, timeout=5)
        # Check if the status code indicates success (2xx) or redirection (3xx)
        if 200 <= response.status_code < 400:
            return True
        else:
            # Handle specific error codes like 404 (Not Found), 403 (Forbidden), etc.
            print(f"URL exists, but returned status code: {response.status_code}")
            return False
    except ConnectionError as e:
        print(f"Connection error (e.g., DNS failure, refused connection): {e}")
        return False
    except Timeout as e:
        print(f"Timeout error: {e}")
        return False
    except HTTPError as e:
        print(f"HTTP error occurred: {e}")
        return False
    except requests.exceptions.RequestException as e:
        # Catch any other requests exception
        print(f"An unexpected error occurred: {e}")
        return False

def get_current_month_lowercase():
    """
    Returns the current month's full name in lowercase (e.g., 'november').
    """
    # Get the current date and time
    now = datetime.now()
    
    # Format as full month name (%B) and convert to lowercase
    month_name = now.strftime("%B").lower()
    
    return month_name

def get_chmp_site_data(url):

    if not url_exists(url):
        return "No additional data found"

    headers = {
        "User-Agent": "Mozilla/5.0",
        "Content-Type": "application/x-www-form-urlencoded"
    }

    response = requests.get(url, headers=headers)
    response.raise_for_status()
    # HTML content
    html_content = response.text

    # Convert to markdown
    h = html2text.HTML2Text()
    h.ignore_links = False   # Keep links
    h.ignore_images = False  # Keep images
    h.body_width = 0         # No forced line wrapping
    markdown_text = h.handle(html_content)

    return markdown_text

def create_chmp_records(site_data: str):
    prompt = f"""
        You are a data extraction assistant. I will provide you with a markdown file from a website containing information about medicines, their approvals, extensions, positive recommendations, and outside Europe approvals. 

        Your task is to convert this information into a JSON with the following structure:

        {{
            "meeting_date": "<date of the meeting>",
            "announcement_date": "<announcement date>",
            "medicines": [
                {{
                "name": "<medicine name>",
                "INN": "<International Nonproprietary Name>",
                "marketing_authorisation_applicant": "<applicant or holder name>",
                "therapeutic_indication": "<indication>",
                "type": "<one of: new_medicine, biosimilar, generic, extension, outside_EU>",
                "url": "<URL for more information>"
                }},
                ...
            ]
        }}

        Requirements:

        1. Each medicine should be a separate JSON object under "medicines".
        2. The "type" field should classify medicines as:
        - "new_medicine" for newly authorized medicines,
        - "biosimilar" for biosimilars,
        - "generic" for generics,
        - "extension" for extensions of existing medicines,
        - "outside_EU" for medicines approved outside Europe.
        3. Extract URLs for each medicine from the markdown (or provide a placeholder if missing).
        4. If the markdown contains multiple sections (e.g., positive recommendations, extensions, outside Europe), blend them as elements in the medicines array.
        5. Keep all fields consistent, avoid extra text or explanation.
        6. Dates (meeting_date and announcement_date) should be extracted from the markdown if present.
        7. Update url field by prepending with 'https://www.ema.europa.eu'

        Provide the JSON as the only output.

        Here is the markdown content:

        {site_data}
    """

    print("Invoking LLM for summarizing positive opinions on the medicines")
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
        data = parse_openai_json(text_response)
        return data
    except json.JSONDecodeError:
        raise ValueError(f"Failed to parse JSON from OpenAI response:\n{text_response}")

def generate_cialert(input_data: str) -> CIAlert:
    prompt = f"""
        You are a Competitive Intelligence (CI) analyst.  

        Input: A JSON block describing a medicine variation or extension, including its name, INN, marketing authorisation holder, therapeutic indication (may be empty), type (e.g., extension, new_medicine), URL, meeting date, announcement date, and full page content from the EMA site. Example:
        {input_data}

        Task:
            1. Read the `site_contents` and identify key information for competitive intelligence, including:
                - Positive or negative opinions
                - Extensions, new indications, or label changes
                - Whether the update applies outside Europe
                - Critical clinical or market insights
            2. Generate only a JSON object following below schema, no additional output, follow the below json schema at any cost:
                {CIAlert.schema_json(indent=2)}

        Requirements for the CIAlert:
            - `date`: Use the announcement date from EMA and reformat as like this example 'September 10, 2025'.
            - `company`: Use the marketing authorisation holder.
            - `item`: Medicine name.
            - `item_class`: Always "Medicine".
            - `category`: "Human Medicines" or type-specific (Extension, New Medicine, Biosimilar, Outside EU).
            - `event_type`: as "EMA CHMP Opinion".
            - `confidence_score`: Rate 0–10 based on strategic impact to the company or market.
            - `summary`: 2–4 concise sentences for executives, highlighting therapeutic relevance, competitive insight, dosage inforamtion and market impact. Read site contents field do perform summary. Include Medicine dosage like this example "Romvimza will be available as 14 mg, 20 mg and 30 mg hard capsules." 
            - `source`: "European Medicines Agency".
            - `tags`: Include disease area, therapeutic area, or market keywords.
            - `risk_flags`: highlight potential regulatory or market risks.
            - `is_critical`: True if the update represents a high-impact change.
            - `url`: The EMA page URL.
            - `alert_type`: "EMA".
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
        return CIAlert(**alert_data)
    except json.JSONDecodeError:
        raise ValueError(f"Failed to parse JSON from OpenAI response:\n{text_response}")

#################################### Main Starts here ######################################

site_list = get_chmp_site_list(search_text="Meeting highlights from the Committee for Medicinal Products for Human", month=get_current_month_lowercase())
print("site_list:", site_list)

for site in site_list:
    response = get_chmp_site_data(url=f"https://www.ema.europa.eu{site}")
    # print(response)
    response = create_chmp_records(site_data=response)
    #print(response)

    if "meeting_date" in response and "announcement_date" in response and 'medicines' in response:
        meeting_date = response['meeting_date']
        announcement_date = response['announcement_date']
        medicines = response['medicines']

        # Initialize DB connection
        db = CIAlertDB()
        print("✅ Database connection opened.")

        for medicine in medicines:
            medicine['meeting_date'] = meeting_date
            medicine['announcement_date'] = announcement_date
            medicine['site_contents'] = get_chmp_site_data(medicine['url'])

            print(medicine)

            alert = generate_cialert(medicine)
            print("Inserting record: ", alert)

            db.insert_alert(alert)

        # Close DB connection
        db.close()
        print("✅ Database connection closed.")




