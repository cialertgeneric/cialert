"""
France ANSM (Agence Nationale de Sécurité du Médicament) Market Authorization Processor Module

This module processes pharmaceutical market authorization data from the French Medicines Agency
(ANSM). It makes POST requests to paginated search results, extracts HTML table data, fetches
detailed information for each medicine, and creates structured CI alerts.

The processing pipeline:
1. Makes POST request to ANSM search endpoint with date range
2. Parses HTML tables across multiple pages (pagination)
3. Extracts medicine records with authorization details
4. Fetches detailed page content for each medicine
5. Processes records through OpenAI to create CIAlert objects
6. Stores validated CIAlert records in a SQLite database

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
from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta
from bs4 import BeautifulSoup
from openai import OpenAI
import streamlit as st
import time

from model.ci_workflow_state import CIAlert
from db.ci_alert_db import CIAlertDB

# Initialize OpenAI client with API key from Streamlit secrets
client = OpenAI(api_key=st.secrets["OPENAI_API_KEY"])


class FrenchANSMProcessor:
    """
    A processor class for extracting market authorization data from French ANSM website.
    
    This class handles the complete workflow of:
    - Making POST requests to ANSM search with pagination
    - Parsing HTML tables containing medicine authorization data
    - Extracting detail page URLs
    - Fetching detailed content for each medicine
    - Using OpenAI to process French content and create structured alerts
    - Storing alerts in a database
    
    Attributes:
        base_url (str): The base URL of the ANSM website
        search_url (str): The URL for search endpoint
        session (requests.Session): HTTP session for requests
    
    Example:
        >>> processor = FrenchANSMProcessor()
        >>> processor.process()
    """
    
    def __init__(self):
        """
        Initialize the FrenchANSMProcessor with URLs and session.
        """
        self.base_url = "https://agence-prd.ansm.sante.fr/php/ecodex/"
        self.search_url = "https://agence-prd.ansm.sante.fr/php/ecodex/index.php"
        self.session = requests.Session()
    
    def get_date_range(self) -> tuple:
        """
        Calculate date range for search query.
        
        Creates date range from start of current year to current date.
        
        Returns:
            tuple: (date_from, date_to) as strings in DD/MM/YYYY format
            
        Example:
            >>> date_from, date_to = processor.get_date_range()
            >>> print(date_from)
            "01/01/2025"
        """
        date_to = datetime.now()
        date_from = datetime(date_to.year, 1, 1)  # Start of current year
        
        date_from_str = date_from.strftime("%d/%m/%Y")
        date_to_str = date_to.strftime("%d/%m/%Y")
        
        return date_from_str, date_to_str
    
    def fetch_search_results(self, page: int = 1) -> Optional[str]:
        """
        Step 1: Make POST request to fetch search results for a specific page.
        
        Args:
            page (int): Page number to fetch (default: 1)
            
        Returns:
            Optional[str]: HTML response, or None if request fails
            
        Example:
            >>> html = processor.fetch_search_results(page=1)
            >>> print(len(html))
        """
        date_from, date_to = self.get_date_range()
        
        # Construct form data
        form_data = {
            'page': str(page),
            'cherche': '1',
            'subsid': '',
            'nomsubs': '',
            'affliste': '0',
            'listeOpen': '0',
            'lstRecherche': 'denomination',
            'radLibelle': '2',
            'txtCaracteres': '',
            'txtDateDebut': date_from,
            'txtDateFin': date_to,
            'lstEtat': '0',
            'lstComm': '0',
            'lstDoc': '0'
        }
        
        # Construct headers
        headers = {
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7',
            'Accept-Encoding': 'gzip, deflate, br, zstd',
            'Accept-Language': 'en-US,en;q=0.9',
            'Cache-Control': 'max-age=0',
            'Connection': 'keep-alive',
            'Content-Type': 'application/x-www-form-urlencoded',
            'Host': 'agence-prd.ansm.sante.fr',
            'Origin': 'https://agence-prd.ansm.sante.fr',
            'Referer': self.search_url,
            'Sec-Fetch-Dest': 'document',
            'Sec-Fetch-Mode': 'navigate',
            'Sec-Fetch-Site': 'same-origin',
            'Sec-Fetch-User': '?1',
            'Upgrade-Insecure-Requests': '1',
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36',
            'sec-ch-ua': '"Chromium";v="140", "Not=A?Brand";v="24", "Google Chrome";v="140"',
            'sec-ch-ua-mobile': '?0',
            'sec-ch-ua-platform': '"macOS"'
        }
        
        try:
            response = self.session.post(
                self.search_url,
                data=form_data,
                headers=headers
            )
            response.raise_for_status()
            return response.text
            
        except Exception as e:
            print(f"    ✗ Error fetching page {page}: {e}")
            return None
    
    def extract_table_records(self, html_content: str) -> List[Dict[str, str]]:
        """
        Step 2: Extract medicine records from HTML table.
        
        Parses HTML to find the results table and extracts all medicine records
        with authorization details.
        
        Args:
            html_content (str): HTML content containing results table
            
        Returns:
            List[Dict[str, str]]: List of medicine records
            
        Example:
            >>> records = processor.extract_table_records(html)
            >>> print(len(records))
        """
        soup = BeautifulSoup(html_content, 'html.parser')
        records = []
        
        # Find the results table
        table = soup.find('table', {'class': 'result'})
        
        if not table:
            return records
        
        # Find all data rows (skip header)
        rows = table.find_all('tr')[1:]  # Skip header row
        
        for row in rows:
            cells = row.find_all('td')
            
            if len(cells) >= 5:
                # Extract link and href
                link_tag = cells[0].find('a')
                
                if link_tag:
                    href = link_tag.get('href', '')
                    full_url = self.base_url + href if href else ''
                    
                    # Extract text, handling <sup> tags
                    name_html = str(link_tag)
                    name_soup = BeautifulSoup(name_html, 'html.parser')
                    medicine_name = name_soup.get_text(strip=True)
                    
                    record = {
                        'medicine_name': medicine_name,
                        'authorization_date': cells[1].get_text(strip=True),
                        'status': cells[2].get_text(strip=True),
                        'commercialization': cells[3].get_text(strip=True),
                        'rcp_date': cells[4].get_text(strip=True),
                        'detail_url': full_url
                    }
                    
                    records.append(record)
        
        return records
    
    def get_total_pages(self, html_content: str) -> int:
        """
        Extract total number of pages from pagination controls.
        
        Args:
            html_content (str): HTML content with pagination
            
        Returns:
            int: Total number of pages
        """
        soup = BeautifulSoup(html_content, 'html.parser')
        
        # Look for pagination indicators
        # Try to find text like "Page 1 sur 17" or similar
        page_text = soup.find(string=lambda t: t and 'Page' in t and 'sur' in t)
        
        if page_text:
            try:
                # Extract "17" from "Page 1 sur 17"
                parts = page_text.split('sur')
                if len(parts) > 1:
                    total_pages = int(parts[1].strip())
                    return total_pages
            except:
                pass
        
        # Default to 17 if not found (as mentioned in requirements)
        return 17
    
    def fetch_all_records(self) -> List[Dict[str, str]]:
        """
        Step 1-2: Fetch records from all pages.
        
        Iterates through all pages, fetching and parsing records from each.
        
        Returns:
            List[Dict[str, str]]: All medicine records from all pages
        """
        print(f"\n[1-2] Fetching search results from ANSM...")
        
        all_records = []
        
        # Fetch first page to get total pages
        first_page_html = self.fetch_search_results(page=1)
        
        if not first_page_html:
            print("  ✗ Failed to fetch first page")
            return []
        
        # Extract records from first page
        first_page_records = self.extract_table_records(first_page_html)
        all_records.extend(first_page_records)
        print(f"  Page 1: {len(first_page_records)} records")
        
        # Get total pages
        total_pages = self.get_total_pages(first_page_html)
        print(f"  Total pages to process: {total_pages}")
        
        # Fetch remaining pages
        for page in range(2, total_pages + 1):
            print(f"  Fetching page {page}/{total_pages}...")
            
            html_content = self.fetch_search_results(page=page)
            
            if html_content:
                page_records = self.extract_table_records(html_content)
                all_records.extend(page_records)
                print(f"    Found {len(page_records)} records")
            
            # Small delay to avoid overwhelming server
            time.sleep(0.5)
        
        print(f"\n✓ Total records extracted: {len(all_records)}")
        return all_records
    
    def fetch_detail_page(self, url: str) -> Optional[str]:
        """
        Step 3: Fetch detailed page content for a medicine.
        
        Args:
            url (str): URL of the medicine detail page
            
        Returns:
            Optional[str]: HTML content of detail page
        """
        try:
            response = self.session.get(url)
            response.raise_for_status()
            return response.text
        except Exception as e:
            print(f"    ⚠ Error fetching detail page: {e}")
            return None
    
    def create_ci_alert_from_record(self, record: Dict[str, str], detail_content: str) -> Optional[CIAlert]:
        """
        Step 4: Use OpenAI to create CIAlert from medicine record and detail page.
        
        Args:
            record (Dict[str, str]): Medicine record from table
            detail_content (str): HTML content from detail page
            
        Returns:
            Optional[CIAlert]: Validated CIAlert object
        """
        # Convert record to JSON
        record_str = json.dumps(record, indent=2, ensure_ascii=False)
        
        # Truncate detail content if too long
        if len(detail_content) > 8000:
            detail_truncated = detail_content[:8000] + "\n... [content truncated]"
        else:
            detail_truncated = detail_content
        
        prompt = f"""Analyze the following French pharmaceutical medicine authorization data from ANSM.
Create a CIAlert object from this information.

Medicine Record:
{record_str}

Detail Page Content (French HTML):
{detail_truncated}

Create a CIAlert object with these fields:
- date: Use the "authorization_date" from record, convert DD/MM/YYYY to format like "January 20, 2025"
- company: Extract company/manufacturer name from detail page content
- item: Use the "medicine_name" from record
- item_class: Set as "Pharmaceutical"
- category: Set as "Market Authorization"
- event_type: Set as ["ANSM Market Authorization"]
- confidence_score: Set to 9.0 (high confidence as this is official regulatory data)
- summary: Create comprehensive summary in ENGLISH analyzing BOTH the record and detail page. Include: medicine name, authorization date, status, active ingredients, pharmaceutical form, company, and any important regulatory information from the detail page.
- source: Set as "ANSM"
- version: Set as 1
- tags: Include relevant tags: ["pharmaceutical", "france", "market_authorization", "ansm"]
- risk_flags: Extract any risk indicators from the detail page content
- is_critical: Set based on status or any critical flags in content
- url: Use the "detail_url" from record
- alert_type: Set as "ANSM"

Return format - a JSON object:
{{
  "date": "January 20, 2025",
  "company": "Company Name",
  "item": "Medicine Name",
  "item_class": "Pharmaceutical",
  "category": "Market Authorization",
  "event_type": ["ANSM Market Authorization"],
  "confidence_score": 9.0,
  "summary": "Summary in English...",
  "source": "ANSM",
  "version": 1,
  "tags": ["pharmaceutical", "france"],
  "risk_flags": [],
  "is_critical": false,
  "url": "detail_url",
  "alert_type": "ANSM"
}}

IMPORTANT:
- Content is in FRENCH - translate summary to ENGLISH
- Extract detailed information from the HTML detail page
- Return actual data values, NOT schema definitions
"""
        
        try:
            response = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {
                        "role": "system",
                        "content": "You are a pharmaceutical regulatory expert analyzing French ANSM data. Content is in French but summaries must be in English."
                    },
                    {"role": "user", "content": prompt}
                ],
                temperature=0,
                response_format={"type": "json_object"}
            )
            
            result = json.loads(response.choices[0].message.content)
            
            # Ensure URL is set
            result['url'] = record['detail_url']
            
            alert = CIAlert(**result)
            return alert
            
        except Exception as e:
            print(f"    ✗ Error creating alert: {e}")
            return None
    
    def process(self, delay_between_requests: float = 1.0):
        """
        Main processing pipeline.
        
        Args:
            delay_between_requests (float): Delay in seconds between detail page requests
        """
        print("=" * 70)
        print("FRANCE ANSM PROCESSOR - Starting Pipeline")
        print("=" * 70)
        
        try:
            # Step 1-2: Fetch all records from all pages
            all_records = self.fetch_all_records()
            
            if not all_records:
                print("\n⚠ No records found")
                return
            
            # Initialize database
            db = CIAlertDB()
            
            print(f"\n[3-4] Processing {len(all_records)} medicine records...")
            
            total_alerts = 0
            failed_count = 0
            
            # Process each record
            for idx, record in enumerate(all_records, 1):
                medicine_name = record.get('medicine_name', 'Unknown')
                print(f"\n  [{idx}/{len(all_records)}] Processing: {medicine_name}")
                
                # Fetch detail page
                detail_content = self.fetch_detail_page(record['detail_url'])
                
                if not detail_content:
                    print(f"    ⚠ Could not fetch detail page")
                    failed_count += 1
                    continue
                
                print(f"    ✓ Fetched detail page ({len(detail_content)} chars)")
                
                # Create alert
                alert = self.create_ci_alert_from_record(record, detail_content)
                
                if alert:
                    try:
                        db.insert_alert(alert)
                        total_alerts += 1
                        print(f"    ✓ Alert saved: {alert.item}")
                    except Exception as e:
                        print(f"    ✗ Error saving alert: {e}")
                        failed_count += 1
                else:
                    print(f"    ⚠ Could not create alert")
                    failed_count += 1
                
                # Delay between requests
                if idx < len(all_records):
                    time.sleep(delay_between_requests)
            
            # Display summary
            print(f"\n{'=' * 70}")
            print(f"PROCESSING COMPLETE")
            print(f"{'=' * 70}")
            print(f"Total records processed: {len(all_records)}")
            print(f"Total alerts created and saved: {total_alerts}")
            print(f"Failed/Skipped: {failed_count}")
            if len(all_records) > 0:
                print(f"Success rate: {(total_alerts/len(all_records)*100):.1f}%")
            
            db.close()
            print("✅ Database connection closed.")
            
        except Exception as e:
            print(f"\n✗ Error in processing pipeline: {e}")
            raise


def main():
    """
    Entry point for France ANSM Alert Processor.
    """
    processor = FrenchANSMProcessor()
    processor.process(delay_between_requests=1.0)


if __name__ == "__main__":
    main()