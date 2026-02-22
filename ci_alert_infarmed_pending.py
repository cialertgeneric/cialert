"""
Portugal Infarmed JSF Market Authorization Processor Module

This module processes pharmaceutical market authorization data from the Portuguese Medicines
Agency (Infarmed) using JSF (JavaServer Faces) AJAX calls. It establishes a session, makes
POST requests with JSF parameters, parses XML responses, and creates structured CI alerts.

The processing pipeline:
1. Accesses the main website to establish session and get cookies
2. Makes JSF AJAX POST request with proper headers and form parameters
3. Parses XML response to extract medicine application data
4. Processes records in batches through Grok (xAI)
5. Stores validated CIAlert records in a SQLite database

Dependencies:
    - openai: For Grok API interactions (xAI uses OpenAI-compatible API)
    - streamlit: For secrets management
    - requests: For HTTP requests and session management
    - beautifulsoup4: For XML parsing
    - pydantic: For data validation

Author: [Your Name]
Date: October 2025
Version: 1.0
"""

import json
import requests
from typing import List, Optional, Dict, Any
from datetime import datetime
from bs4 import BeautifulSoup
from openai import OpenAI
import streamlit as st
import xml.etree.ElementTree as ET
from xml.sax.saxutils import unescape
import re
from pprint import pprint

from model.ci_workflow_state import CIAlert
from db.ci_alert_db import CIAlertDB

# Initialize Grok (xAI) client with API key from Streamlit secrets
client = OpenAI(
    api_key=st.secrets["XAI_API_KEY"],
    base_url="https://api.x.ai/v1"
)


class InfarmedJSFProcessor:
    """
    A processor class for extracting market authorization data from Infarmed JSF application.
    
    This class handles the complete workflow of:
    - Establishing session with Infarmed JSF website
    - Making JSF AJAX POST request with proper headers and form data
    - Parsing XML response containing medicine application data
    - Using Grok (xAI) to batch-process records and extract structured alerts
    - Storing alerts in a database

    Attributes:
        base_url (str): The base URL of the Infarmed website
        target_url (str): The URL for medicine applications page
        session (requests.Session): HTTP session for maintaining cookies
        batch_size (int): Number of records to process in one Grok API call
    
    Example:
        >>> processor = InfarmedJSFProcessor()
        >>> processor.process()
    """
    
    def __init__(self, batch_size: int = 10):
        """
        Initialize the InfarmedJSFProcessor with URLs and session.
        
        Args:
            batch_size (int): Number of records to process per Grok API call (default: 10)
        """
        self.base_url = "https://extranet.infarmed.pt"
        self.target_url = "https://extranet.infarmed.pt/ServicosOnline-fo/listpmg/listapedidosmedicamentos.jsf"
        self.session = requests.Session()
        self.batch_size = batch_size

    def establish_session(self) -> bool:
        """
        Step 1: Access the main website to establish session and obtain cookies.
        
        Makes an initial GET request to the JSF page to establish a session
        and receive necessary cookies and ViewState for subsequent POST calls.
        
        Returns:
            bool: True if session established successfully, False otherwise
            
        Example:
            >>> processor = InfarmedJSFProcessor()
            >>> success = processor.establish_session()
            >>> print(success)
            True
        """
        print(f"\n[1] Establishing session with Infarmed JSF application...")
        print(f"    URL: {self.target_url}")
        
        try:
            response = self.session.get(self.target_url)
            response.raise_for_status()
            
            # Check if we got cookies
            cookies = self.session.cookies.get_dict()
            
            # Extract ViewState if needed (JSF specific)
            soup = BeautifulSoup(response.text, 'html.parser')
            viewstate = soup.find('input', {'name': 'javax.faces.ViewState'})
            
            if viewstate:
                self.viewstate = viewstate.get('value')
                print(f"  ViewState extracted: {self.viewstate[:50]}...")
            
            print(f"✓ Session established")
            print(f"  Cookies received: {len(cookies)} cookie(s)")
            
            return True
            
        except Exception as e:
            print(f"✗ Failed to establish session: {e}")
            return False
    
    def fetch_medicine_applications(self, records_start_page: int = 0, records_per_page: int = 10) -> Optional[str]:
        """
        Step 2: Make JSF AJAX POST request to fetch medicine application data.

        Constructs the JSF POST request with proper headers, cookies, and form parameters
        to retrieve medicine application data as XML.

        Args:
            records_start_page (int): Starting record index for pagination (default: 0)
            records_per_page (int): Number of records to retrieve per page (default: 10)

        Returns:
            Optional[str]: XML response string, or None if request fails

        Example:
            >>> processor = InfarmedJSFProcessor()
            >>> processor.establish_session()
            >>> xml_data = processor.fetch_medicine_applications()
            >>> print(len(xml_data))
        """
        print(f"\n[2] Fetching medicine application data via JSF AJAX...")
        print(f"    Page offset: {records_start_page}, Records per page: {records_per_page}")

        # Construct form data (JSF AJAX parameters)
        form_data = {
            'javax.faces.partial.ajax': 'true',
            'javax.faces.source': 'mainForm:pedidosMedGenDataTable',
            'javax.faces.partial.execute': 'mainForm:pedidosMedGenDataTable',
            'javax.faces.partial.render': 'mainForm:pedidosMedGenDataTable',
            'mainForm:pedidosMedGenDataTable': 'mainForm:pedidosMedGenDataTable',
            'mainForm:pedidosMedGenDataTable_pagination': 'true',
            'mainForm:pedidosMedGenDataTable_first': str(records_start_page),
            'mainForm:pedidosMedGenDataTable_rows': str(records_per_page),
            'mainForm:pedidosMedGenDataTable_skipChildren': 'true',
            'mainForm:pedidosMedGenDataTable_encodeFeature': 'true',
            'mainForm': 'mainForm',
            'mainForm:tipoPedido': '0',
            'mainForm:pedidosMedGenDataTable_selection': '',
            'mainForm:pedidosMedGenDataTable_rppDD': str(records_per_page),
            'mainForm:medRef': '',
            'mainForm:dci': '',
            'mainForm:pedidosMedGenDataTable_sortKey': 'mainForm:pedidosMedGenDataTable:dataPubColumn',
            'mainForm:pedidosMedGenDataTable_sortDir': '-1',
        }


        # Add ViewState if available
        if hasattr(self, 'viewstate'):
            form_data['javax.faces.ViewState'] = self.viewstate
            print(f"    Using ViewState: {self.viewstate}")
        else:
            print(f"    ⚠ No ViewState available!")

        print(f"    Key pagination params: first={records_start_page}, rows={records_per_page}")
        
        # Construct headers
        headers = {
            'accept': 'application/xml, text/xml, */*; q=0.01',
            'accept-encoding': 'gzip, deflate, br, zstd',
            'accept-language': 'en-US,en;q=0.9',
            'connection': 'keep-alive',
            'content-type': 'application/x-www-form-urlencoded; charset=UTF-8',
            'faces-request': 'partial/ajax',
            'host': 'extranet.infarmed.pt',
            'origin': self.base_url,
            'referer': self.target_url,
            'sec-ch-ua': '"Chromium";v="140", "Not=A?Brand";v="24", "Google Chrome";v="140"',
            'sec-ch-ua-mobile': '?0',
            'user-agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36',
            'x-requested-with': 'XMLHttpRequest'
        }
        
        try:
            response = self.session.post(
                self.target_url,
                data=form_data,
                headers=headers
            )
            response.raise_for_status()

            print(f"✓ XML response received ({len(response.text)} characters)")

            # Extract and update ViewState from response for next request
            self._update_viewstate_from_response(response.text)

            return response.text

        except Exception as e:
            print(f"✗ Failed to fetch medicine applications: {e}")
            return None
    
    def _update_viewstate_from_response(self, xml_response: str) -> None:
        """
        Extract and update ViewState from JSF AJAX XML response.

        JSF applications return an updated ViewState in each AJAX response,
        which must be used for subsequent requests to maintain proper state.

        Args:
            xml_response (str): The XML response from JSF AJAX call
        """
        try:
            # JSF returns ViewState in a CDATA section within <update> tags
            # Format: <update id="j_id1:javax.faces.ViewState:0"><![CDATA[746858469480126265:-1323475161674463762]]></update>
            viewstate_pattern = r'<update id="[^"]*javax\.faces\.ViewState[^"]*"><!\[CDATA\[(.*?)\]\]></update>'
            match = re.search(viewstate_pattern, xml_response)

            if match:
                new_viewstate = match.group(1)
                old_viewstate = self.viewstate if hasattr(self, 'viewstate') else 'None'

                if new_viewstate != old_viewstate:
                    self.viewstate = new_viewstate
                    print(f"  ↻ ViewState CHANGED: {old_viewstate} → {new_viewstate}")
                else:
                    print(f"  ⊙ ViewState unchanged: {new_viewstate}")
            else:
                print(f"  ⚠ No ViewState found in response (keeping current ViewState)")
                # Debug: Print a snippet of the response to see what we're getting
                print(f"  Response snippet: {xml_response[:500]}")
        except Exception as e:
            print(f"  ⚠ Error updating ViewState: {e}")

    def parse_xml_response(self, xml_data: str) -> List[Dict[str, str]]:
        """
        Step 3: Parse XML response to extract medicine application records.
        
        Parses the JSF AJAX XML response and extracts structured medicine data.
        
        Args:
            xml_data (str): XML response string
            
        Returns:
            List[Dict[str, str]]: List of medicine application records
            
        Example:
            >>> records = processor.parse_xml_response(xml_data)
            >>> print(len(records))
            10
        """
        print(f"\n[3] Parsing XML response...")
        
        try:
            # Parse XML using Grok since structure may be complex
            # This is more flexible than manual parsing

            records = self._extract_records_with_grok(xml_data)
            
            print(f"✓ Extracted {len(records)} medicine application records")
            if records:
                print(f"  Sample record: {records[0].get('medicine_name', 'N/A')}")
            
            return records
            
        except Exception as e:
            print(f"✗ Error parsing XML: {e}")
            return []
    
    def _extract_records_with_grok(self, xml_data: str) -> List[Dict[str, str]]:
        """
        Helper method to extract structured records from XML using Grok (xAI).

        Args:
            xml_data (str): XML response string

        Returns:
            List[Dict[str, str]]: Extracted records
        """
        # Truncate XML if too long
        xml_truncated = xml_data
        print(xml_data[:1000])

        prompt = f"""Parse the following XML response from a Portuguese pharmaceutical regulatory system (Infarmed).
Extract ALL medicine application records into a structured JSON array.

XML Data:
{xml_truncated}

Extract each record with these fields (translate Portuguese field names):
- order_date: Publication/order date (format: DD-MM-YYYY)
- order_number: Application/order number
- company: Company name
- address: Company address
- delivery_date: Delivery/request date (format: DD-MM-YYYY)
- medicine_name: Medicine/product name
- active_ingredient: Active ingredient (DCI/INN)
- dosage: Dosage/strength
- form: Pharmaceutical form (in Portuguese)
- brand_name: Reference brand name
- brand_dosage: Reference brand dosage
- brand_form: Reference brand form
- manufacturer: Manufacturer name

Return format:
{{
  "records": [
    {{
      "order_date": "09-10-2025",
      "order_number": "738527",
      "company": "Company Name",
      "address": "Full Address",
      "delivery_date": "08-10-2025",
      "medicine_name": "Medicine Name",
      "active_ingredient": "Active Ingredient",
      "dosage": "150 mg",
      "form": "Pharmaceutical Form",
      "brand_name": "Brand Name",
      "brand_dosage": "Dosage",
      "brand_form": "Form",
      "manufacturer": "Manufacturer Name"
    }},
    ...
  ]
}}

Extract ALL records found in the XML. Return empty array if no records found.
"""

        try:
            response = client.chat.completions.create(
                model="grok-4-fast-reasoning",
                messages=[
                    {
                        "role": "system",
                        "content": "You are an expert at parsing pharmaceutical regulatory XML data. Extract structured information accurately."
                    },
                    {"role": "user", "content": prompt}
                ],
                temperature=0,
                response_format={"type": "json_object"}
            )

            result = json.loads(response.choices[0].message.content)
            return result.get('records', [])

        except Exception as e:
            print(f"  ⚠ Error extracting records with Grok: {e}")
            return []
    
    def create_ci_alerts_from_batch(self, records: List[Dict[str, str]], source_url: str) -> List[CIAlert]:
        """
        Step 4: Use Grok to create CIAlert records from a batch of medicine records.

        Sends a batch of records to Grok (xAI) to extract structured
        pharmaceutical data and create properly formatted CIAlert records.
        
        Args:
            records (List[Dict[str, str]]): List of medicine application records
            source_url (str): The source URL for attribution
            
        Returns:
            List[CIAlert]: A list of validated CIAlert objects
            
        Example:
            >>> alerts = processor.create_ci_alerts_from_batch(records, url)
            >>> print(f"Created {len(alerts)} alerts")
        """
        print(f"  Processing batch of {len(records)} records with Grok...")
        
        if not records:
            print("    ⚠ No records to process")
            return []
        
        # Convert records to formatted string
        records_str = json.dumps(records, indent=2, ensure_ascii=False)
        
        # Construct prompt
        prompt = f"""Analyze the following Portuguese pharmaceutical medicine application data from Infarmed.
Convert EACH record into a separate CIAlert object.

These are PENDING marketing authorization applications in Portugal.

Medicine Application Records:
{records_str}

For each record, create a CIAlert object with these fields:
- date: Use the "publish_date" field, convert DD-MM-YYYY to format like "October 8, 2025"
- company: Use the "company" field
- item: Use the "medicine_name" field and dosage / strength
- item_class: Set as "Pharmaceutical"
- category: Set as "Marketing Authorization Application"
- event_type: Set as ["Infarmed Pending Application"]
- confidence_score: Set to 9.0 (high confidence as this is official regulatory data)
- summary: Create a summary including: medicine name, active ingredient, dosage, form, company, reference brand (if available), and order number. Example: "[Medicine Name] ([Active Ingredient] [Dosage]) in [Form] has been submitted for marketing authorization by [Company]. Reference product: [Brand Name]. Application number: [Order Number]."
- source: Set as "Infarmed"
- version: Set as 1
- tags: Include relevant tags: ["pharmaceutical", "portugal", "pending_application", "infarmed", active ingredient name]
- risk_flags: Set as ["pending_approval", "new_application"]
- is_critical: Set to false
- url: Use the source_url provided
- alert_type: Set as "Infarmed"

Return format - a JSON object with an "alerts" array:
{{
  "alerts": [
    {{
      "date": "October 8, 2025",
      "company": "Company Name",
      "item": "Medicine Name",
      "item_class": "Pharmaceutical",
      "category": "Marketing Authorization Application",
      "event_type": ["Infarmed Pending Application"],
      "confidence_score": 9.0,
      "summary": "Summary text...",
      "source": "Infarmed",
      "version": 1,
      "tags": ["pharmaceutical", "portugal"],
      "risk_flags": ["pending_approval"],
      "is_critical": false,
      "url": "source_url",
      "alert_type": "Infarmed"
    }},
    ...
  ]
}}

Create one alert for EACH record. Return actual data values, NOT schema definitions.
"""
        
        try:
            response = client.chat.completions.create(
                model="grok-4-fast-reasoning",
                messages=[
                    {
                        "role": "system",
                        "content": "You are a pharmaceutical regulatory expert analyzing Infarmed data to extract structured CI alerts. Process ALL records in each batch."
                    },
                    {"role": "user", "content": prompt}
                ],
                temperature=0,
                response_format={"type": "json_object"}
            )

            result = json.loads(response.choices[0].message.content)
            alerts_data = result.get('alerts', [])

            if not alerts_data:
                print(f"    ⚠ No alerts extracted from batch")
                return []

            # Validate and create CIAlert objects
            alerts = []
            for idx, alert_data in enumerate(alerts_data, 1):
                try:
                    pprint(alert_data)
                    alert_data['url'] = source_url
                    alert = CIAlert(**alert_data)
                    alerts.append(alert)
                except Exception as e:
                    print(f"    ⚠ Error validating alert {idx}: {e}")
                    continue

            print(f"    ✓ Created {len(alerts)} valid alerts from batch")
            return alerts

        except Exception as e:
            print(f"    ✗ Error processing batch with Grok: {e}")
            return []
    
    def process_records_in_batches(self, records: List[Dict[str, str]], source_url: str, db: CIAlertDB) -> int:
        """
        Process all records in batches and save to database.
        
        Args:
            records (List[Dict[str, str]]): All medicine application records
            source_url (str): Source URL for attribution
            db (CIAlertDB): Database connection
            
        Returns:
            int: Total number of alerts successfully saved
        """
        print(f"\n[4-5] Processing {len(records)} records in batches of {self.batch_size}...")
        
        total_alerts = 0
        total_batches = (len(records) + self.batch_size - 1) // self.batch_size
        
        for batch_idx in range(0, len(records), self.batch_size):
            batch_records = records[batch_idx:batch_idx + self.batch_size]
            batch_num = (batch_idx // self.batch_size) + 1
            
            print(f"\n  Batch {batch_num}/{total_batches} ({len(batch_records)} records):")
            
            # Process batch
            alerts = self.create_ci_alerts_from_batch(batch_records, source_url)
            
            # Save alerts
            if alerts:
                for alert in alerts:
                    try:
                        db.insert_alert(alert)
                        total_alerts += 1
                        print(f"    ✓ Alert saved: {alert.company} - {alert.item}")
                    except Exception as e:
                        print(f"    ✗ Error saving alert: {e}")
            else:
                print(f"    ⊘ No alerts created from this batch")
        
        return total_alerts
    
    def process(self):
        """
        Main processing pipeline that orchestrates the entire workflow.
        
        Executes the complete CI alert extraction process:
        1. Establishes session with Infarmed JSF website
        2. Makes JSF AJAX POST request to fetch medicine data
        3. Parses XML response to extract records
        4. Processes records in batches through Grok (xAI)
        5. Validates and stores extracted alerts in database
        
        Returns:
            None
        """
        print("=" * 70)
        print("PORTUGAL INFARMED JSF PROCESSOR - Starting Pipeline")
        print("=" * 70)
        
        try:
            # Step 1: Establish session
            if not self.establish_session():
                print("\n✗ Failed to establish session. Aborting.")
                return
            
            for i in range(570, 1070, 10):
                # Step 2: Fetch medicine applications via JSF POST
                print("id : ", i)
                xml_data = self.fetch_medicine_applications(records_start_page=i, records_per_page=10)
                
                if not xml_data:
                    print("\n✗ Failed to fetch medicine application data. Aborting.")
                    return
                
                # Step 3: Parse XML response
                records = self.parse_xml_response(xml_data)
                
                if not records:
                    print("\n⚠ No medicine application records found")
                    return
                
                # Initialize database
                db = CIAlertDB()
                
                # Step 4-5: Process records and save
                total_alerts = self.process_records_in_batches(records, self.target_url, db)
                
                # Display summary
                print(f"\n{'=' * 70}")
                print(f"PROCESSING COMPLETE")
                print(f"{'=' * 70}")
                print(f"Total records extracted: {len(records)}")
                print(f"Total alerts created and saved: {total_alerts}")
                if len(records) > 0:
                    print(f"Success rate: {(total_alerts/len(records)*100):.1f}%")
                
                # Close DB
                db.close()
                print("✅ Database connection closed.")
            
        except Exception as e:
            print(f"\n✗ Error in processing pipeline: {e}")
            raise


def main():
    """
    Entry point for the Portugal Infarmed JSF Alert Processor application.
    
    Usage:
        python portugal_infarmed_jsf_processor.py
    """
    processor = InfarmedJSFProcessor(batch_size=10)
    processor.process()


if __name__ == "__main__":
    main()
