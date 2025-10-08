"""
Swedish Läkemedelsverket (Medical Products Agency) CI Alert Processor Module

This module processes pharmaceutical market authorization data from the Swedish Medical Products
Agency (Läkemedelsverket) API. It establishes a session, fetches market authorization data via
POST request, analyzes the data using OpenAI GPT-4o-mini, and stores structured CI alerts in
a database.

The processing pipeline:
1. Accesses the main website to establish session and get cookies
2. Makes POST request to search API with date range (last 6 months)
3. Retrieves medicine authorization data in JSON format
4. Sends records to OpenAI for structured data extraction
5. Stores validated CIAlert records in a SQLite database

Dependencies:
    - openai: For GPT-4o-mini API interactions
    - streamlit: For secrets management
    - requests: For HTTP requests and session management
    - pydantic: For data validation

Author: [Your Name]
Date: October 2025
Version: 1.0
"""

import json
import requests
from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta
from openai import OpenAI
import streamlit as st
from pprint import pprint

from model.ci_workflow_state import CIAlert
from db.ci_alert_db import CIAlertDB

# Initialize OpenAI client with API key from Streamlit secrets
client = OpenAI(api_key=st.secrets["OPENAI_API_KEY"])


class SwedishLakemedelsverketProcessor:
    """
    A processor class for extracting and storing market authorization CI alerts from Swedish agency.
    
    This class handles the complete workflow of:
    - Establishing session with Läkemedelsverket website
    - Making POST request to search API with proper headers and cookies
    - Fetching market authorization data for last 6 months
    - Using OpenAI to process records and extract structured alerts
    - Storing alerts in a database
    
    Attributes:
        base_url (str): The base URL of the Läkemedelsverket website
        search_url (str): The API endpoint for medicine product search
        session (requests.Session): HTTP session for maintaining cookies
    
    Example:
        >>> processor = SwedishLakemedelsverketProcessor()
        >>> processor.process()
    """
    
    def __init__(self):
        """
        Initialize the SwedishLakemedelsverketProcessor with API URLs and session.
        
        Sets up the API endpoints and creates a requests session for
        maintaining cookies across requests.
        """
        self.base_url = "https://www.lakemedelsverket.se"
        self.main_page_url = "https://www.lakemedelsverket.se/sv/sok-lakemedelsfakta?activeTab=1"
        self.search_url = "https://www.lakemedelsverket.se/api/lmfrest/searchmedprod"
        self.session = requests.Session()
    
    def establish_session(self) -> bool:
        """
        Step 1: Access the main website to establish session and obtain cookies.
        
        Makes an initial GET request to the main search page to establish
        a session and receive necessary cookies for subsequent API calls.
        
        Returns:
            bool: True if session established successfully, False otherwise
            
        Example:
            >>> processor = SwedishLakemedelsverketProcessor()
            >>> success = processor.establish_session()
            >>> print(success)
            True
        """
        print(f"\n[1] Establishing session with Läkemedelsverket...")
        print(f"    URL: {self.main_page_url}")
        
        try:
            response = self.session.get(self.main_page_url)
            response.raise_for_status()
            
            # Check if we got cookies
            cookies = self.session.cookies.get_dict()
            
            print(f"✓ Session established")
            print(f"  Cookies received: {len(cookies)} cookie(s)")
            
            return True
            
        except Exception as e:
            print(f"✗ Failed to establish session: {e}")
            return False
    
    def get_date_range(self) -> tuple:
        """
        Calculate date range for the search query.
        
        Creates date range from 6 months ago to current date in the format
        required by the API (ISO format with timezone offset).
        
        Returns:
            tuple: (date_from, date_to) as ISO formatted strings
            
        Example:
            >>> processor = SwedishLakemedelsverketProcessor()
            >>> date_from, date_to = processor.get_date_range()
            >>> print(date_from)
            "2025-04-06T20:00:00.000-04:00"
        """
        # Current date
        date_to = datetime.now()
        
        # 6 months back
        date_from = date_to - timedelta(days=180)
        
        # Format with timezone (using UTC offset -04:00 as in example)
        date_from_str = date_from.strftime("%Y-%m-%dT20:00:00.000-04:00")
        date_to_str = date_to.strftime("%Y-%m-%dT20:00:00.000-04:00")
        
        return date_from_str, date_to_str
    
    def fetch_market_authorizations(self) -> Optional[Dict[str, Any]]:
        """
        Step 2: Make POST request to search API to fetch market authorization data.
        
        Constructs the POST request with proper headers, cookies, and payload
        to retrieve medicine authorization data for the last 6 months.
        
        Returns:
            Optional[Dict[str, Any]]: JSON response with medicine data, or None if request fails
            
        Raises:
            requests.exceptions.HTTPError: If the HTTP request fails
            
        Example:
            >>> processor = SwedishLakemedelsverketProcessor()
            >>> processor.establish_session()
            >>> data = processor.fetch_market_authorizations()
            >>> print(len(data['medprodResults']))
        """
        print(f"\n[2] Fetching market authorization data...")
        
        # Get date range
        date_from, date_to = self.get_date_range()
        print(f"  Date range: {date_from} to {date_to}")
        
        # Construct payload
        payload = {
            "approvalDateFrom": date_from,
            "approvalDateThru": date_to,
            "ascending": True,
            "dateFrom": date_from,
            "dateTo": date_to,
            "market": "",
            "narcClass": "2",
            "open": "0",
            "prescript": "0",
            "prodClasses": "ALL, MEP, NLM, RAP, TVB, VBL, VUM",
            "productAgg": True,
            "registrationDateType": "1",
            "sale": "0",
            "skip": 0,
            "sort": "name",
            "status": "1",
            "take": 40,
            "vetHum": "1"
        }
        
        # Construct headers
        headers = {
            "accept": "application/json, text/plain, */*",
            "accept-encoding": "gzip, deflate, br, zstd",
            "accept-language": "en",
            "cache-control": "no-cache, no-store, must-revalidate",
            "content-type": "application/json",
            "origin": self.base_url,
            "user-agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36"
        }
        
        try:
            response = self.session.post(
                self.search_url,
                json=payload,
                headers=headers
            )
            response.raise_for_status()
            
            data = response.json()
            
            # Get results count
            results = data.get('medprodResults', [])
            print(f"✓ Market authorization data retrieved")
            print(f"  Total results: {len(results)}")
            
            return data
            
        except Exception as e:
            print(f"✗ Failed to fetch market authorization data: {e}")
            return None
    
    def construct_medicine_url(self, record: Dict[str, Any]) -> str:
        """
        Construct the detailed medicine page URL from record data.
        
        Creates URL in format:
        https://www.lakemedelsverket.se/sv/sok-lakemedelsfakta/lakemedel/{nplId}/{medname}
        
        Where medname = "{medprodName}-{strength}-{pharmFormSwe}" in lowercase with spaces replaced by hyphens
        
        Args:
            record (Dict[str, Any]): Medicine record containing nplId, medprodName, strength, pharmFormSwe
            
        Returns:
            str: Constructed URL to the medicine detail page
            
        Example:
            >>> url = processor.construct_medicine_url(record)
            >>> print(url)
            "https://www.lakemedelsverket.se/sv/sok-lakemedelsfakta/lakemedel/20241118000047/kodein-extractumpharma-30-mg-tablett"
        """
        # Extract components
        npl_id = record.get('nplId', '')
        med_prod_name = record.get('medprodName', '')
        strength = record.get('strength', '')
        pharm_form = record.get('pharmFormSwe', '')
        
        # Construct medname: "{medprodName}-{strength}-{pharmFormSwe}"
        medname = f"{med_prod_name}-{strength}-{pharm_form}"
        
        # Convert to lowercase and replace spaces with hyphens
        medname = medname.lower().replace(' ', '-')
        
        # Construct URL
        url1 = f"{self.base_url}/sv/sok-lakemedelsfakta/lakemedel/{npl_id}/{medname}"
        url2 = f"{self.base_url}/api/lmfrest/medprod?id={npl_id}"
        
        return url1, url2
    
    def fetch_medicine_page_content(self, url: str) -> Optional[str]:
        """
        Fetch the HTML content of a medicine detail page.
        
        Args:
            url (str): The URL of the medicine detail page
            
        Returns:
            Optional[str]: HTML content of the page, or None if request fails
            
        Example:
            >>> content = processor.fetch_medicine_page_content(url)
            >>> print(len(content))
            15420
        """
        try:
            response = self.session.get(url)
            response.raise_for_status()
            return response.text
        except Exception as e:
            print(f"    ⚠ Error fetching medicine page: {e}")
            return None

    def extract_text_from_html(self, html_content: str) -> str:
        """
        Extract clean text content from HTML using BeautifulSoup.
        
        Removes script tags, style tags, and extracts readable text content
        in a structured format suitable for OpenAI processing.
        
        Args:
            html_content (str): Raw HTML content
            
        Returns:
            str: Cleaned text content with basic structure preserved
            
        Example:
            >>> text = processor.extract_text_from_html(html_content)
            >>> print(text[:100])
        """
        from bs4 import BeautifulSoup
        
        try:
            # Parse HTML
            soup = BeautifulSoup(html_content, 'html.parser')
            
            # Remove script and style elements
            for script in soup(["script", "style", "noscript"]):
                script.decompose()
            
            # Get text content
            text = soup.get_text(separator='\n', strip=True)
            
            # Clean up multiple newlines
            lines = [line.strip() for line in text.split('\n') if line.strip()]
            cleaned_text = '\n'.join(lines)
            
            return cleaned_text
            
        except Exception as e:
            print(f"    ⚠ Error extracting text from HTML: {e}")
            # Return first 5000 chars of raw HTML as fallback
            return html_content
    
    def create_ci_alert_from_record(self, record: Dict[str, Any], page_content: str, medicine_url: str) -> Optional[CIAlert]:
        """
        Step 3: Use OpenAI to create a CIAlert from a medicine record.
        
        Sends the Swedish medicine authorization record to OpenAI GPT-4o-mini
        to extract structured pharmaceutical data.
        
        Args:
            record (Dict[str, Any]): Medicine record from the API response
            
        Returns:
            Optional[CIAlert]: A validated CIAlert object, or None if processing fails
            
        Example:
            >>> alert = processor.create_ci_alert_from_record(record)
            >>> print(alert.item)
            "Adhesa"
        """
        # Convert record to formatted JSON string
        record_str = json.dumps(record, indent=2, ensure_ascii=False)

        # page_content = self.extract_text_from_html(page_content)

        # print(page_content)
        
        # Extract key information for URL construction
        npl_id = record.get('nplId', '')
        
        # Construct prompt for OpenAI
        prompt = f"""
Analyze the following Swedish pharmaceutical medicine authorization data from Läkemedelsverket.
Create a CIAlert object from this information.

Medicine Data (Swedish)
{page_content}

Create a CIAlert object with these fields:
- date: Use Godkännandedatum or Approval date (YYYY-MM-DD) to fill this date information; convert the date to  format  like "October 7, 2025" 
- company: Use the "organizationName" field (company name)
- item: Use the "medprodName" field (medicine name) and strength
- item_class: Set as "Pharmaceutical"
- category: Set as "Market Authorization"
- event_type: Set as ["Swedish Market Authorization"]
- confidence_score: Set to 9.0 (high confidence as this is official regulatory data)
- summary: Create a comprehensive summary in English including: medicine name, active substances (activeSubstances), pharmaceutical form (pharmFormSwe translated to English), strength, product class (prodClassSwe translated to English), organization name, and NPL ID. Example: "[Medicine Name] containing [Active Substances] in [Form] strength [Strength] has been authorized in Sweden. Product class: [Class]. NPL ID: [nplId]. Manufacturer: [Organization]. Also, add 1 or 2 more brief statements on the approval or medicine if possible"
- source: Set as "MPA"
- version: Set as 1
- tags: Include relevant tags: ["pharmaceutical", "sweden", "market_authorization", "lakemedelsverket", active substances names]
- risk_flags: Extract risk indicators from flags (isPimp, isUnderAdditionalMonitoring, isBiologicSubstance, isAntimicrobial, etc.). Include "additional_monitoring" if isUnderAdditionalMonitoring is true
- is_critical: Set to true if isUnderAdditionalMonitoring is true or has safety-related flags, otherwise false
- url: Construct as {medicine_url}
- alert_type: Set as "MPA"

Return format - a JSON object with the alert data:
{{
  "date": "October 7, 2025",
  "company": "Company Name",
  "item": "Medicine Name",
  "item_class": "Pharmaceutical",
  "category": "Market Authorization",
  "event_type": ["Swedish Market Authorization"],
  "confidence_score": 9.0,
  "summary": "Summary text here...",
  "source": "MPA",
  "version": 1,
  "tags": ["Pharmaceutical", "Sweden", "Market Authorization"],
  "risk_flags": ["risk_indicator"],
  "is_critical": false,
  "url": "https://www.lakemedelsverket.se/...",
  "alert_type": "MPA"
}}

IMPORTANT: 
- The data is in Swedish, but create the summary in English
- Translate Swedish pharmaceutical terms to English (e.g., "Tablett" -> "Tablet", "Läkemedel" -> "Medicine")
- Extract all available information from the record
- Pay attention to monitoring flags and biological/antimicrobial indicators
- Return actual data values, NOT schema definitions
"""
        
        try:
            # Call OpenAI API
            response = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {
                        "role": "system",
                        "content": "You are a pharmaceutical regulatory expert analyzing Swedish Läkemedelsverket data to extract structured CI alerts. The source data is in Swedish but summaries should be in English."
                    },
                    {"role": "user", "content": prompt}
                ],
                temperature=0,
                response_format={"type": "json_object"}
            )
            
            # Parse JSON response
            result = json.loads(response.choices[0].message.content)
            
            # Validate and create CIAlert
            alert = CIAlert(**result)
            return alert
            
        except json.JSONDecodeError as e:
            print(f"    ✗ JSON parsing error: {e}")
            return None
        except Exception as e:
            print(f"    ✗ Error creating alert: {e}")
            return None
    
    def process(self):
        """
        Main processing pipeline that orchestrates the entire workflow.
        
        Executes the complete CI alert extraction process:
        1. Establishes session with Läkemedelsverket website
        2. Fetches market authorization data via POST request
        3. For each medicine record:
           a. Constructs the medicine detail page URL
           b. Fetches the HTML content of the detail page
           c. Processes both API data and page content through OpenAI
        4. Validates and stores extracted alerts in the database
        
        The method provides detailed console output showing progress through each step
        and displays statistics on completion.
        
        Returns:
            None
            
        Side Effects:
            - Prints progress information to console
            - Makes HTTP requests to Läkemedelsverket API
            - Inserts records into the database via CIAlertDB
            - Closes database connection on completion
            
        Example:
            >>> processor = SwedishLakemedelsverketProcessor()
            >>> processor.process()
            ======================================================================
            SWEDISH LÄKEMEDELSVERKET PROCESSOR - Starting Pipeline
            ======================================================================
            [1] Establishing session with Läkemedelsverket...
            ✓ Session established
            ...
        """
        print("=" * 70)
        print("SWEDISH LÄKEMEDELSVERKET PROCESSOR - Starting Pipeline")
        print("=" * 70)
        
        try:
            # Step 1: Establish session
            if not self.establish_session():
                print("\n✗ Failed to establish session. Aborting.")
                return
            
            # Step 2: Fetch market authorization data
            api_response = self.fetch_market_authorizations()
            
            if not api_response:
                print("\n✗ Failed to fetch market authorization data. Aborting.")
                return
            
            # Extract medicine records
            med_records = api_response.get('medprodResults', [])
            
            if not med_records:
                print("\n⚠ No medicine authorization records found")
                return
            
            # Initialize database connection
            db = CIAlertDB()
            
            print(f"\n[3-4] Processing {len(med_records)} medicine records...")
            
            total_alerts = 0
            failed_count = 0
            
            # Process each medicine
            for idx, record in enumerate(med_records, 1):
                medicine_name = record.get('medprodName', 'Unknown')
                npl_id = record.get('nplId', 'N/A')
                
                print(f"\n  [{idx}/{len(med_records)}] Processing: {medicine_name} (NPL: {npl_id})")
                
                # Construct medicine detail page URL
                medicine_url, medicine_json_url = self.construct_medicine_url(record)
                print(f"    Medicine URL: {medicine_url}")
                
                # Fetch medicine detail page content
                page_content = self.fetch_medicine_page_content(medicine_json_url)
                
                if not page_content:
                    print(f"    ⚠ Could not fetch medicine page content")
                    failed_count += 1
                    continue
                
                print(f"    ✓ Fetched page content ({len(page_content)} chars)")
                
                # Step 3: Create alert using OpenAI with both API data and page content
                alert = self.create_ci_alert_from_record(record, page_content, medicine_url)
                
                if alert:
                    # Step 4: Save to database
                    try:
                        db.insert_alert(alert)
                        total_alerts += 1
                        print(f"    ✓ Alert saved: {alert.item}")
                    except Exception as e:
                        print(f"    ✗ Error saving alert: {e}")
                        failed_count += 1
                else:
                    print(f"    ⚠ Could not create alert from data")
                    failed_count += 1
            
            # Display completion summary
            print(f"\n{'=' * 70}")
            print(f"PROCESSING COMPLETE")
            print(f"{'=' * 70}")
            print(f"Total medicines processed: {len(med_records)}")
            print(f"Total alerts created and saved: {total_alerts}")
            print(f"Failed/Skipped: {failed_count}")
            if len(med_records) > 0:
                print(f"Success rate: {(total_alerts/len(med_records)*100):.1f}%")
            
            # Close DB connection
            db.close()
            print("✅ Database connection closed.")
            
        except Exception as e:
            print(f"\n✗ Error in processing pipeline: {e}")
            raise


def main():
    """
    Entry point for the Swedish Läkemedelsverket Alert Processor application.
    
    Initializes the SwedishLakemedelsverketProcessor and runs the complete processing pipeline.
    This function is called when the script is run directly.
    
    Usage:
        python sweden_lakemedelsverket_processor.py
        
    Example:
        >>> if __name__ == "__main__":
        ...     main()
    """
    # Initialize processor
    processor = SwedishLakemedelsverketProcessor()
    
    # Run the pipeline
    processor.process()


if __name__ == "__main__":
    main()