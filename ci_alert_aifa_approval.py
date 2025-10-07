"""
AIFA (Agenzia Italiana del Farmaco) Medicine Alert Processor Module

This module processes pharmaceutical data from the Italian Medicines Agency (AIFA) API.
It retrieves the latest medicines data, fetches detailed information for each medicine using
their AIC6 code, analyzes the data using OpenAI GPT-4o-mini, and stores structured CI alerts
in a database.

The processing pipeline:
1. Fetches latest medicines data from AIFA API endpoint
2. Extracts "medicinali" records and their AIC6 codes
3. For each AIC6 code, fetches detailed medicine information
4. Sends medicine details to OpenAI for structured data extraction
5. Stores validated CIAlert records in a SQLite database

Dependencies:
    - openai: For GPT-4o-mini API interactions
    - streamlit: For secrets management
    - requests: For HTTP requests
    - pydantic: For data validation

Author: [Your Name]
Date: October 2025
Version: 1.0
"""

import json
import requests
from typing import List, Optional, Dict, Any
from datetime import datetime
from openai import OpenAI
import streamlit as st
import time

from model.ci_workflow_state import CIAlert
from db.ci_alert_db import CIAlertDB

# Initialize OpenAI client with API key from Streamlit secrets
client = OpenAI(api_key=st.secrets["OPENAI_API_KEY"])


class AIFAMedicineProcessor:
    """
    A processor class for extracting and storing medicine CI alerts from AIFA API.
    
    This class handles the complete workflow of:
    - Fetching latest medicines data from AIFA API
    - Extracting AIC6 codes from medicine records
    - Fetching detailed information for each medicine
    - Using OpenAI to process medicine data and extract structured alerts
    - Storing alerts in a database
    
    Attributes:
        base_url (str): The base URL of the AIFA API
        latest_medicines_url (str): The URL for latest medicines endpoint
        detail_search_url (str): The URL template for detailed medicine search
    
    Example:
        >>> processor = AIFAMedicineProcessor()
        >>> processor.process()
    """
    
    def __init__(self):
        """
        Initialize the AIFAMedicineProcessor with AIFA API URLs.
        
        Sets up the API endpoints for fetching latest medicines and detailed
        medicine information.
        """
        self.base_url = "https://api.aifa.gov.it"
        self.latest_medicines_url = "https://api.aifa.gov.it/bds-ms/statistiche/ultimi"
        self.detail_search_url = "https://api.aifa.gov.it/aifa-bdf-eif-be/1.0.0/formadosaggio/ricerca"
    
    def fetch_latest_medicines(self) -> Dict[str, Any]:
        """
        Step 1: Fetch the latest medicines data from AIFA API.
        
        Retrieves the latest medicines and package information from the
        AIFA statistics endpoint.
        
        Returns:
            Dict[str, Any]: JSON response containing latest medicines and packages data
            
        Raises:
            requests.exceptions.HTTPError: If the HTTP request fails
            requests.exceptions.RequestException: For other request-related errors
            
        Example:
            >>> processor = AIFAMedicineProcessor()
            >>> data = processor.fetch_latest_medicines()
            >>> print(data['status'])
            200
        """
        print(f"\n[1] Fetching latest medicines from AIFA API...")
        print(f"    URL: {self.latest_medicines_url}")
        
        response = requests.get(self.latest_medicines_url)
        response.raise_for_status()
        
        data = response.json()
        print(f"✓ Latest medicines data retrieved")
        print(f"  Status: {data.get('status')}")
        
        return data
    
    def extract_medicinali_records(self, api_response: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Step 2: Extract medicine records from the API response.
        
        Parses the API response to extract the "medicinali" array containing
        medicine information including AIC6 codes.
        
        Args:
            api_response (Dict[str, Any]): The JSON response from the API
            
        Returns:
            List[Dict[str, Any]]: List of medicine records with AIC6 codes
            
        Example:
            >>> records = processor.extract_medicinali_records(data)
            >>> print(len(records))
            50
        """
        print(f"\n[2] Extracting medicinali records...")
        
        data_section = api_response.get('data', {})
        medicinali = data_section.get('medicinali', [])
        
        # Filter records that have AIC6 codes
        valid_records = [rec for rec in medicinali if rec.get('aic6')]
        
        print(f"✓ Found {len(medicinali)} total medicine records")
        print(f"✓ Found {len(valid_records)} records with AIC6 codes")
        
        if valid_records:
            print(f"  Sample record: {valid_records[0].get('nome')} (AIC6: {valid_records[0].get('aic6')})")
        
        return valid_records
    
    def fetch_medicine_details(self, aic6: str) -> Optional[Dict[str, Any]]:
        """
        Step 3: Fetch detailed medicine information using AIC6 code.
        
        Constructs a search query URL with the AIC6 code and retrieves
        detailed medicine information including dosage forms, packages,
        active ingredients, and authorization details.
        
        Args:
            aic6 (str): The AIC6 code of the medicine (e.g., "052150")
            
        Returns:
            Optional[Dict[str, Any]]: Detailed medicine data, or None if request fails
            
        Example:
            >>> details = processor.fetch_medicine_details("052150")
            >>> print(details['status'])
            200
        """
        # Construct the search URL with AIC6
        query = f"{aic6} (AIC6)"
        params = {
            'query': query,
            'exact': 'true',
            'page': '0'
        }
        
        try:
            response = requests.get(self.detail_search_url, params=params)
            response.raise_for_status()
            
            data = response.json()
            
            if data.get('status') == 200:
                content = data.get('data', {}).get('content', [])
                if content:
                    return data
            
            return None
            
        except Exception as e:
            print(f"    ⚠ Error fetching details for AIC6 {aic6}: {e}")
            return None
    
    def create_ci_alert_from_medicine(self, medicine_record: Dict[str, Any], 
                                      medicine_details: Dict[str, Any], aic6: Optional[str]) -> Optional[CIAlert]:
        """
        Step 4: Use OpenAI to create a CIAlert from medicine data.
        
        Sends the medicine record and detailed information to OpenAI GPT-4o-mini
        to extract structured pharmaceutical data. The data is in Italian and
        will be processed accordingly.
        
        Args:
            medicine_record (Dict[str, Any]): Basic medicine record from latest endpoint
            medicine_details (Dict[str, Any]): Detailed medicine information from search
            
        Returns:
            Optional[CIAlert]: A validated CIAlert object, or None if processing fails
            
        Example:
            >>> alert = processor.create_ci_alert_from_medicine(record, details)
            >>> print(alert.item)
            "EXEMESTANE AUROBINDO ITALIA"
        """
        # Combine both datasets for comprehensive information
        combined_data = {
            "basic_info": medicine_record,
            "detailed_info": medicine_details
        }
        
        # Convert to formatted JSON string
        data_str = json.dumps(combined_data, indent=2, ensure_ascii=False)
        
        # Construct prompt for OpenAI
        prompt = f"""
Analyze the following Italian pharmaceutical medicine data from AIFA (Agenzia Italiana del Farmaco).
Create a CIAlert object from this information.

Medicine Data (Italian):
{data_str}

Create a CIAlert object with these fields:
- date: Extract the authorization date (dataAutorizzazione fiels in json data) format YYYY-MM-DDT00:00:00...., convert to format like "September 28, 2025". For example: "dataAutorizzazione": "2025-09-30T00:00:00.000+00:00", convert that to September 30, 2025.
- company: Use the "nomeTitolare" or "aziendaTitolare" field (company name)
- item: Use the "nome" or "denominazioneMedicinale" field (medicine name)
- item_class: Set as "Pharmaceutical"
- category: Set as "Medicine Authorization"
- event_type: Set as ["AIFA Medicine Registration"]
- confidence_score: Set to 9.0 (high confidence as this is official regulatory data)
- summary: Create a comprehensive summary in English including: medicine name, active ingredients (principiAttiviIt), pharmaceutical form (formaFarmaceutica), dosage, ATC code, authorization date, and administrative status. Example: "[Medicine Name] containing [Active Ingredients] in [Form] has been registered by AIFA. ATC Code: [code]. Authorization date: [date]. Status: [status]. Plus add any further details based on the page content"
- source: Set as "AIFA"
- version: Set as 1
- tags: Include relevant tags extracted from the data: ["pharmaceutical", "italy", "aifa", medicine category, active ingredients]
- risk_flags: Identify any risk indicators from flags (flagAlcol, flagGuida, flagDopante, etc.) or status fields
- is_critical: Set based on medicine status and flags (true if suspended, revoked, or has safety flags)
- url: Construct as "https://api.aifa.gov.it/aifa-bdf-eif-be/1.0.0/formadosaggio/ricerca?query={aic6}%20(AIC6)&exact=true&page=0"
- alert_type: Set as "AIFA"

Return format - a JSON object with the alert data:
{{
  "date": "September 28, 2025",
  "company": "Company Name",
  "item": "Medicine Name",
  "item_class": "Pharmaceutical",
  "category": "Medicine Authorization",
  "event_type": ["AIFA Medicine Registration"],
  "confidence_score": 9.0,
  "summary": "Summary text here...",
  "source": "AIFA",
  "version": 1,
  "tags": ["pharmaceutical", "italy", "aifa"],
  "risk_flags": ["risk_indicator"],
  "is_critical": false,
  "url": "https://api.aifa.gov.it/...",
  "alert_type": "AIFA"
}}

IMPORTANT: 
- The data is in Italian, but create the summary in English
- Extract all available information from both basic_info and detailed_info
- Pay attention to safety flags and administrative status
- Return actual data values, NOT schema definitions
"""
        
        try:
            # Call OpenAI API
            response = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {
                        "role": "system",
                        "content": "You are a pharmaceutical regulatory expert analyzing AIFA (Italian Medicines Agency) data to extract structured CI alerts. The source data is in Italian but summaries should be in English."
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
    
    def process(self, delay_between_requests: float = 0.5):
        """
        Main processing pipeline that orchestrates the entire workflow.
        
        Executes the complete CI alert extraction process:
        1. Fetches latest medicines data from AIFA API
        2. Extracts medicine records with AIC6 codes
        3. For each medicine, fetches detailed information
        4. Processes each medicine through OpenAI to create alerts
        5. Validates and stores extracted alerts in the database
        
        Args:
            delay_between_requests (float): Delay in seconds between API requests
                                           to avoid rate limiting (default: 0.5)
        
        The method provides detailed console output showing progress through each step
        and displays statistics on completion.
        
        Returns:
            None
            
        Side Effects:
            - Prints progress information to console
            - Makes multiple HTTP requests to AIFA API
            - Inserts records into the database via CIAlertDB
            - Closes database connection on completion
            
        Example:
            >>> processor = AIFAMedicineProcessor()
            >>> processor.process()
            ======================================================================
            AIFA MEDICINE PROCESSOR - Starting Pipeline
            ======================================================================
            [1] Fetching latest medicines from AIFA API...
            ✓ Latest medicines data retrieved
            ...
        """
        print("=" * 70)
        print("AIFA MEDICINE PROCESSOR - Starting Pipeline")
        print("=" * 70)
        
        try:
            # Step 1: Fetch latest medicines
            api_response = self.fetch_latest_medicines()
            
            # Step 2: Extract medicinali records
            medicinali_records = self.extract_medicinali_records(api_response)
            
            if not medicinali_records:
                print("\n⚠ No medicine records with AIC6 codes found")
                return
            
            # Initialize database connection
            db = CIAlertDB()
            
            print(f"\n[3-4] Processing {len(medicinali_records)} medicines...")
            
            total_alerts = 0
            failed_count = 0
            
            # Process each medicine
            for idx, record in enumerate(medicinali_records, 1):
                aic6 = record.get('aic6')
                medicine_name = record.get('nome', 'Unknown')
                
                print(f"\n  [{idx}/{len(medicinali_records)}] Processing: {medicine_name} (AIC6: {aic6})")
                
                # Step 3: Fetch detailed information
                medicine_details = self.fetch_medicine_details(aic6)
                
                if not medicine_details:
                    print(f"    ⚠ Could not fetch details for AIC6 {aic6}")
                    failed_count += 1
                    continue
                
                # Step 4: Create alert using OpenAI
                alert = self.create_ci_alert_from_medicine(record, medicine_details, aic6)
                
                if alert:
                    # Step 5: Save to database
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
                
                # Delay between requests to avoid rate limiting
                if idx < len(medicinali_records):
                    time.sleep(delay_between_requests)
            
            # Display completion summary
            print(f"\n{'=' * 70}")
            print(f"PROCESSING COMPLETE")
            print(f"{'=' * 70}")
            print(f"Total medicines processed: {len(medicinali_records)}")
            print(f"Total alerts created and saved: {total_alerts}")
            print(f"Failed/Skipped: {failed_count}")
            if len(medicinali_records) > 0:
                print(f"Success rate: {(total_alerts/len(medicinali_records)*100):.1f}%")
            
            # Close DB connection
            db.close()
            print("✅ Database connection closed.")
            
        except Exception as e:
            print(f"\n✗ Error in processing pipeline: {e}")
            raise


def main():
    """
    Entry point for the AIFA Medicine Alert Processor application.
    
    Initializes the AIFAMedicineProcessor and runs the complete processing pipeline.
    This function is called when the script is run directly.
    
    Usage:
        python aifa_medicine_processor.py
        
    You can customize the delay between API requests:
        processor = AIFAMedicineProcessor()
        processor.process(delay_between_requests=1.0)  # 1 second delay
        
    Example:
        >>> if __name__ == "__main__":
        ...     main()
    """
    # Initialize processor
    processor = AIFAMedicineProcessor()
    
    # Run the pipeline with 0.5 second delay between requests
    processor.process(delay_between_requests=0.5)


if __name__ == "__main__":
    main()