"""
CBG (College ter Beoordeling van Geneesmiddelen) New Market Authorization Alert Processor Module

This module processes new pharmaceutical market authorization data from the Dutch Medicines
Evaluation Board (CBG) website. It extracts tabular data from a specific search results table,
analyzes the records using OpenAI GPT-4o-mini, and stores structured CI alerts in a database.

The processing pipeline:
1. Reads the CBG website URL with new market authorization data
2. Extracts data from the HTML table with summary="Search Results"
3. Sends all records to OpenAI for batch processing and structured data extraction
4. Stores validated CIAlert records in a SQLite database

Dependencies:
    - openai: For GPT-4o-mini API interactions
    - streamlit: For secrets management
    - requests: For HTTP requests
    - beautifulsoup4: For HTML parsing
    - pydantic: For data validation

Author: [Your Name]
Date: October 2025
Version: 1.0
"""

import json
import requests
from typing import List, Optional, Dict
from datetime import datetime
from bs4 import BeautifulSoup
from openai import OpenAI
import streamlit as st

from model.ci_workflow_state import CIAlert
from db.ci_alert_db import CIAlertDB

# Initialize OpenAI client with API key from Streamlit secrets
client = OpenAI(api_key=st.secrets["OPENAI_API_KEY"])


class CBGNewAuthorizationProcessor:
    """
    A processor class for extracting and storing new market authorization CI alerts from CBG website.
    
    This class handles the complete workflow of:
    - Fetching content from the CBG website
    - Extracting tabular data from the search results table
    - Using OpenAI to batch-process all records and extract structured data
    - Storing alerts in a database
    
    Attributes:
        base_url (str): The base URL of the CBG website
        target_url (str): The URL for CBG new market authorization data query
        batch_size (int): Number of records to process per OpenAI API call
    
    Example:
        >>> processor = CBGNewAuthorizationProcessor()
        >>> processor.process()
    """
    
    def __init__(self, batch_size: int = 20):
        """
        Initialize the CBGNewAuthorizationProcessor with target URL and batch size.
        
        The URL is pre-configured to query new market authorization records from
        the CBG Geneesmiddelen Informatie Bank (Medicines Information Bank).
        
        Args:
            batch_size (int): Number of records to process in one OpenAI call (default: 20)
        """
        self.base_url = "https://www.geneesmiddeleninformatiebank.nl/ords"
        self.target_url = "https://www.geneesmiddeleninformatiebank.nl/ords/f?p=111:2::NEWRVG:::P0_DOMAIN,P0_LANG,P2_QS,P2_AS_PROD,P2_AS_RVGNR,P2_AS_EU1,P2_AS_EU2,P2_AS_ACTSUB,P2_AS_INACTSUB,P2_AS_NOTINACT,P2_AS_ADDM,P2_AS_ARMM,P2_AS_APPDATE,P2_AS_APPDATS,P2_AS_ATC,P2_AS_PHARM,P2_AS_MAH,P2_AS_ROUTE,P2_AS_AUTHS,P2_AS_TGTSP,P2_AS_INDIC,P2_AS_TXTF,P2_AS_TXTI,P2_AS_TXTC,P2_RESPAGE,P2_SORT,P2_RESPPG,P2_OPTIONS:H,EN,%5C%5C,%5C%5C,%5C%5C,%5C%5C,%5C%5C,%5C%5C,%5C%5C,,,,25-11-2025,01-08-2025,%5C%5C,%5C%5C,%5C%5C,%5C%5C,%5C%5C,%5C%5C,%5C%5C,%5C%5C,%5C%5C,%5C%5C,1,PRODA,1000,"
        self.batch_size = batch_size
    
    def read_website_content(self) -> str:
        """
        Step 1: Read the content of the CBG website.
        
        Fetches the HTML content from the target URL containing new market
        authorization records.
        
        Returns:
            str: The HTML content of the webpage
            
        Raises:
            requests.exceptions.HTTPError: If the HTTP request fails
            requests.exceptions.RequestException: For other request-related errors
            
        Example:
            >>> processor = CBGNewAuthorizationProcessor()
            >>> html = processor.read_website_content()
            >>> print(len(html))
        """
        print(f"\n[1] Reading website: {self.target_url}")
        response = requests.get(self.target_url)
        response.raise_for_status()
        print("✓ Website content retrieved")
        return response.text
    
    def extract_search_results_table(self, html_content: str) -> List[Dict[str, str]]:
        """
        Step 2: Extract data from the search results table.
        
        Locates the HTML table with summary="Search Results" and extracts all rows.
        Expected table structure:
        - Header row with column names
        - Data rows with: Date, Marketing Authorization Number, Product Name, etc.
        
        Args:
            html_content (str): The HTML content to parse
            
        Returns:
            List[Dict[str, str]]: A list of dictionaries, each representing a table row
                                 with column headers as keys, plus a 'url' field containing
                                 the link to the record's detail page
                       
        Example:
            >>> records = processor.extract_search_results_table(html)
            >>> print(records[0])
            {'date': '16-09-2025', 'rvg_number': 'RVG 125600', 'product_name': 'Abirateron...', 'url': 'https://...'}
        """
        print("\n[2] Extracting data from search results table...")
        soup = BeautifulSoup(html_content, 'html.parser')
        records = []
        
        # Find the specific table with summary="Search Results"
        search_table = soup.find('table', {'summary': 'Search Results'})
        
        if not search_table:
            print("  ⚠ Table with summary='Search Results' not found")
            print("  Attempting to find any table with search results...")
            # Fallback: try to find table by other means
            search_table = soup.find('table', class_=lambda x: x and 'search' in x.lower() if x else False)
            
            if not search_table:
                # Try finding any table that looks like it has the data
                tables = soup.find_all('table')
                for table in tables:
                    # Check if table has at least 3 columns
                    first_row = table.find('tr')
                    if first_row and len(first_row.find_all(['th', 'td'])) >= 3:
                        search_table = table
                        print(f"  Found potential data table")
                        break
        
        if not search_table:
            print("  ✗ Could not locate search results table")
            return []
        
        # Extract table headers
        header_row = search_table.find('tr')
        if not header_row:
            print("  ✗ No header row found in table")
            return []
        
        headers = []
        for th in header_row.find_all(['th', 'td']):
            header_text = th.get_text(strip=True)
            headers.append(header_text)
        
        print(f"  Table headers: {headers}")
        
        # Extract data rows
        data_rows = search_table.find_all('tr')[1:]  # Skip header row
        
        for row in data_rows:
            cells = row.find_all(['td', 'th'])
            if len(cells) >= 3:  # Ensure we have at least date, RVG, and product name
                record = {}
                
                # Extract cell data
                for idx, cell in enumerate(cells):
                    if idx < len(headers):
                        key = headers[idx] if headers[idx] else f'column_{idx}'
                        record[key] = cell.get_text(strip=True)
                    else:
                        record[f'column_{idx}'] = cell.get_text(strip=True)
                
                # Extract URL from the first cell with a link (usually product name)
                record_url = None
                for cell in cells:
                    link = cell.find('a', href=True)
                    if link:
                        href = link['href']
                        # Handle relative and absolute URLs
                        if href.startswith('http'):
                            record_url = href
                        else:
                            # Remove leading slash if present to avoid double slashes
                            href = href.lstrip('/')
                            record_url = f"{self.base_url}/{href}"
                        break  # Use the first link found
                
                # Add the URL to the record
                if record_url:
                    record['url'] = record_url
                else:
                    record['url'] = self.target_url  # Fallback to main page
                
                records.append(record)
        
        print(f"✓ Extracted {len(records)} records from search results table")
        if records:
            print(f"  Sample record keys: {list(records[0].keys())}")
            if 'url' in records[0]:
                print(f"  Sample URL: {records[0]['url']}")
        
        return records
    
    def create_ci_alerts_from_batch(self, records: List[Dict[str, str]], source_url: str, batch_num: int, total_batches: int) -> List[CIAlert]:
        """
        Step 3: Use OpenAI to create CIAlert records from a batch of new authorization records.
        
        Sends a batch of records to OpenAI GPT-4o-mini to extract structured pharmaceutical data.
        The AI is prompted to convert each new market authorization record into a properly
        formatted CIAlert record.
        
        Args:
            records (List[Dict[str, str]]): List of dictionary records with authorization data
            source_url (str): The source URL of the data (used for attribution)
            batch_num (int): Current batch number
            total_batches (int): Total number of batches
            
        Returns:
            List[CIAlert]: A list of validated CIAlert objects extracted from the records.
                          Returns empty list if no relevant data found or on error.
                          
        Notes:
            - Uses GPT-4o-mini model with temperature=0 for consistent results
            - Expects JSON response format with "alerts" array
            - Each alert is validated against the CIAlert Pydantic model
            - Invalid alerts are logged and skipped
            
        Example:
            >>> records = [{"Date": "16-09-2025", "RVG": "RVG 125600", ...}, ...]
            >>> alerts = processor.create_ci_alerts_from_batch(records, "https://...", 1, 4)
            >>> print(f"Created {len(alerts)} alerts")
        """
        print(f"  Batch {batch_num}/{total_batches}: Processing {len(records)} records with OpenAI...")
        
        if not records:
            print("    ⚠ No records to process")
            return []
        
        # Convert records to a formatted string for the prompt
        records_str = json.dumps(records, indent=2, ensure_ascii=False)
        
        # Construct detailed prompt for OpenAI
        prompt = f"""
Analyze the following new market authorization records from CBG (Dutch Medicines Evaluation Board).
Convert EACH record into a separate CIAlert object.

These are pharmaceutical products that have received NEW MARKET AUTHORIZATION in the Netherlands.

New Authorization Records:
{records_str}

For each record, create a CIAlert object with these fields:
- date: Extract the authorization date from the record, convert to format like "September 16, 2025"
- company: Extract company name from the product name or Marketing Authorization Holder field if available
- item: Use the full product name from the record
- item_class: Set as "Pharmaceutical"
- category: Set as "New Market Authorization"
- event_type: Set as ["CBG New Market Authorization"]
- confidence_score: Set to 9.0 (high confidence as this is official regulatory data)
- summary: Create a summary including the RVG number (if available), product name, and authorization date. Example: "Marketing authorization RVG XXXXX for [product_name] was granted in the Netherlands on [date]. This new authorization was recorded in the CBG Geneesmiddelen Informatie Bank."
- source: Set as "CBG"
- version: Set as 1
- tags: Include relevant tags: ["pharmaceutical", "netherlands", "new_authorization", "market_approval", "cbg"]
- risk_flags: Set as ["new_product", "market_entry"]
- is_critical: Set to false (new authorizations are informational but not critical alerts)
- url: Use the source URL provided
- alert_type: Set as "CBG"

Return format - a JSON object with an "alerts" array containing alert objects:
{{
  "alerts": [
    {{
      "date": "September 16, 2025",
      "company": "Company Name",
      "item": "Product Name",
      "item_class": "Pharmaceutical",
      "category": "New Market Authorization",
      "event_type": ["CBG New Market Authorization"],
      "confidence_score": 9.0,
      "summary": "Summary text here...",
      "source": "CBG",
      "version": 1,
      "tags": ["pharmaceutical", "netherlands", "new_authorization"],
      "risk_flags": ["new_product", "market_entry"],
      "is_critical": false,
      "url": "source_url",
      "alert_type": "CBG"
    }},
    ...
  ]
}}

IMPORTANT: 
- Create one alert object for EACH record in the input
- Return actual data values, NOT schema definitions
- Ensure all text is properly formatted and any non-ASCII characters are preserved
- Extract all available information from each record
- If a field is missing, make reasonable inferences from the product name
- Do not drop any record in conversion
"""
        
        try:
            # Call OpenAI API
            response = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {
                        "role": "system",
                        "content": "You are a pharmaceutical regulatory expert analyzing CBG new market authorization data to extract structured CI alerts. These represent new pharmaceutical products entering the Dutch market."
                    },
                    {"role": "user", "content": prompt}
                ],
                temperature=0,  # Use deterministic output
                response_format={"type": "json_object"}  # Force JSON response
            )
            
            # Parse JSON response
            result = json.loads(response.choices[0].message.content)
            
            # Get the alerts array
            alerts_data = result.get('alerts', [])
            
            if not alerts_data:
                print(f"  ⚠ No alerts extracted from records")
                return []
            
            # Validate and create CIAlert objects
            alerts = []
            for idx, alert_data in enumerate(alerts_data, 1):
                try:
                    # URL is already in the record data from extraction
                    # No need to override with source_url
                    # Validate against Pydantic model
                    alert = CIAlert(**alert_data)
                    alerts.append(alert)
                except Exception as e:
                    print(f"    ⚠ Error validating alert {idx}: {e}")
                    continue
            
            print(f"    ✓ Created {len(alerts)} valid alerts from batch")
            return alerts
            
        except json.JSONDecodeError as e:
            print(f"    ✗ JSON parsing error: {e}")
            print(f"    Response preview: {response.choices[0].message.content[:500]}...")
            return []
        except Exception as e:
            print(f"    ✗ Error processing batch with OpenAI: {e}")
            return []
    
    def process_records_in_batches(self, records: List[Dict[str, str]], source_url: str) -> List[CIAlert]:
        """
        Process all records in batches to avoid overwhelming OpenAI API.
        
        Divides the records into smaller batches and processes each batch
        through OpenAI, collecting all alerts.
        
        Args:
            records (List[Dict[str, str]]): All records to process
            source_url (str): The source URL for attribution
            
        Returns:
            List[CIAlert]: Combined list of all alerts from all batches
            
        Example:
            >>> records = [... 81 records ...]
            >>> alerts = processor.process_records_in_batches(records, url)
            >>> print(f"Created {len(alerts)} alerts total")
        """
        print(f"\n[3] Processing {len(records)} records in batches of {self.batch_size}...")
        
        all_alerts = []
        total_batches = (len(records) + self.batch_size - 1) // self.batch_size
        
        # Process in batches
        for batch_idx in range(0, len(records), self.batch_size):
            batch_records = records[batch_idx:batch_idx + self.batch_size]
            batch_num = (batch_idx // self.batch_size) + 1
            
            # Process batch with OpenAI
            alerts = self.create_ci_alerts_from_batch(
                batch_records, 
                source_url, 
                batch_num, 
                total_batches
            )
            
            all_alerts.extend(alerts)
        
        print(f"\n✓ Created {len(all_alerts)} total alerts from {len(records)} records")
        return all_alerts
    
    def save_alerts_to_db(self, alerts: List[CIAlert], db: CIAlertDB) -> int:
        """
        Step 4: Save all CIAlert records to the database.
        
        Iterates through the list of alerts and saves each one to the database
        using the provided database connection.
        
        Args:
            alerts (List[CIAlert]): List of CIAlert objects to save
            db (CIAlertDB): Database connection object
            
        Returns:
            int: Number of alerts successfully saved
            
        Example:
            >>> alerts = [alert1, alert2, alert3]
            >>> db = CIAlertDB()
            >>> count = processor.save_alerts_to_db(alerts, db)
            >>> print(f"Saved {count} alerts")
        """
        print(f"\n[4] Saving {len(alerts)} alerts to database...")
        
        saved_count = 0
        for idx, alert in enumerate(alerts, 1):
            try:
                db.insert_alert(alert)
                saved_count += 1
                print(f"  ✓ Alert {idx}/{len(alerts)} saved: {alert.item}")
            except Exception as e:
                print(f"  ✗ Error saving alert {idx}: {e}")
        
        print(f"✓ Successfully saved {saved_count}/{len(alerts)} alerts")
        return saved_count
    
    def process(self):
        """
        Main processing pipeline that orchestrates the entire workflow.
        
        Executes the complete CI alert extraction process:
        1. Reads the CBG website content
        2. Extracts data from the search results table (summary="Search Results")
        3. Processes all records through OpenAI to create structured alerts
        4. Validates and stores extracted alerts in the database
        
        The method provides detailed console output showing progress through each step
        and displays statistics on completion.
        
        Returns:
            None
            
        Side Effects:
            - Prints progress information to console
            - Inserts records into the database via CIAlertDB
            - Closes database connection on completion
            
        Example:
            >>> processor = CBGNewAuthorizationProcessor()
            >>> processor.process()
            ======================================================================
            CBG NEW MARKET AUTHORIZATION PROCESSOR - Starting Pipeline
            ======================================================================
            [1] Reading website: https://www.geneesmiddeleninformatiebank.nl/...
            ✓ Website content retrieved
            ...
        """
        print("=" * 70)
        print("CBG NEW MARKET AUTHORIZATION PROCESSOR - Starting Pipeline")
        print("=" * 70)
        
        try:
            # Step 1: Read website
            html_content = self.read_website_content()
            
            # Step 2: Extract data from search results table
            records = self.extract_search_results_table(html_content)
            
            if not records:
                print("\n⚠ No new authorization records found in search results table")
                return
            
            # Step 3: Create alerts from records using OpenAI (in batches)
            alerts = self.process_records_in_batches(records, self.target_url)
            
            if not alerts:
                print("\n⚠ No alerts could be created from records")
                return
            
            # Initialize database connection
            db = CIAlertDB()
            
            # Step 4: Save alerts to database
            saved_count = self.save_alerts_to_db(alerts, db)
            
            # Display completion summary
            print(f"\n{'=' * 70}")
            print(f"PROCESSING COMPLETE")
            print(f"{'=' * 70}")
            print(f"Total records extracted: {len(records)}")
            print(f"Total alerts created: {len(alerts)}")
            print(f"Total alerts saved: {saved_count}")
            if len(records) > 0:
                print(f"Success rate: {(saved_count/len(records)*100):.1f}%")
            
            # Close DB connection
            db.close()
            print("✅ Database connection closed.")
            
        except Exception as e:
            print(f"\n✗ Error in processing pipeline: {e}")
            raise


def main():
    """
    Entry point for the CBG New Market Authorization Alert Processor application.
    
    Initializes the CBGNewAuthorizationProcessor and runs the complete processing pipeline.
    This function is called when the script is run directly.
    
    Usage:
        python cbg_new_authorization_processor.py
        
    You can customize the batch size:
        processor = CBGNewAuthorizationProcessor(batch_size=20)
        processor.process()
        
    Example:
        >>> if __name__ == "__main__":
        ...     main()
    """
    # Initialize processor with batch size of 20 records per API call
    processor = CBGNewAuthorizationProcessor(batch_size=20)
    
    # Run the pipeline
    processor.process()


if __name__ == "__main__":
    main()
