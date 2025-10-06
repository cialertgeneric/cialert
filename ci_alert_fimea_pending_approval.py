"""
CI Alert Processor Module

This module processes pharmaceutical regulatory documents from the Finnish Medicines Agency (Fimea)
website. It extracts PDF documents, analyzes their content using OpenAI GPT-4o-mini, and stores
structured CI alerts in a database.

The processing pipeline:
1. Reads the Fimea website for pending marketing authorization applications
2. Extracts PDF links from the webpage
3. Downloads and parses PDF documents page by page
4. Uses OpenAI to extract structured pharmaceutical data from each page
5. Stores validated CIAlert records in a SQLite database

Dependencies:
    - openai: For GPT-4o-mini API interactions
    - streamlit: For secrets management
    - requests: For HTTP requests
    - beautifulsoup4: For HTML parsing
    - PyPDF2: For PDF text extraction
    - pydantic: For data validation

Author: Noesys Inc
Date: October 2025
Version: 1.0
"""

import os
import sqlite3
import json
import requests
from typing import List, Optional
from datetime import datetime
from pydantic import BaseModel, Field
from bs4 import BeautifulSoup
from openai import OpenAI
import PyPDF2
from io import BytesIO
import streamlit as st

from model.ci_workflow_state import CIAlert
from db.ci_alert_db import CIAlertDB

# Initialize OpenAI client with API key from Streamlit secrets
client = OpenAI(api_key=st.secrets["OPENAI_API_KEY"])


class CIAlertProcessor:
    """
    A processor class for extracting and storing pharmaceutical CI alerts from Fimea website.
    
    This class handles the complete workflow of:
    - Fetching content from the Fimea website
    - Extracting PDF links
    - Reading PDF content page by page
    - Using OpenAI to extract structured data
    - Storing alerts in a database
    
    Attributes:
        base_url (str): The base URL of the Fimea website
        target_url (str): The specific URL for pending marketing authorization applications
    
    Example:
        >>> processor = CIAlertProcessor()
        >>> processor.process()
    """
    
    def __init__(self):
        """
        Initialize the CIAlertProcessor with Fimea website URLs.
        
        Sets up the base URL and target URL for the Finnish Medicines Agency
        pending marketing authorization applications page.
        """
        self.base_url = "https://fimea.fi"
        self.target_url = "https://fimea.fi/en/marketing_authorisations/marketing_authorisation_application/pending_marketing_authorisation_applications"
    
    
    def read_website_content(self) -> str:
        """
        Step 1: Read the content of the Fimea website.
        
        Fetches the HTML content from the target URL containing pending marketing
        authorization applications.
        
        Returns:
            str: The HTML content of the webpage
            
        Raises:
            requests.exceptions.HTTPError: If the HTTP request fails
            requests.exceptions.RequestException: For other request-related errors
            
        Example:
            >>> processor = CIAlertProcessor()
            >>> html = processor.read_website_content()
            >>> print(len(html))
        """
        print(f"\n[1] Reading website: {self.target_url}")
        response = requests.get(self.target_url)
        response.raise_for_status()
        print("✓ Website content retrieved")
        return response.text
    
    def extract_pdf_links(self, html_content: str) -> List[str]:
        """
        Step 2: Extract PDF links from the HTML content.
        
        Parses the HTML content to find all PDF links. Handles both relative and
        absolute URLs, converting relative URLs to absolute by prepending the base URL.
        
        Args:
            html_content (str): The HTML content to parse
            
        Returns:
            List[str]: A list of absolute URLs pointing to PDF documents
            
        Example:
            >>> html = '<a href="/docs/file.pdf">Download</a>'
            >>> links = processor.extract_pdf_links(html)
            >>> print(links)
            ['https://fimea.fi/docs/file.pdf']
        """
        print("\n[2] Extracting PDF links...")
        soup = BeautifulSoup(html_content, 'html.parser')
        pdf_links = []
        
        # Find all anchor tags with href attributes
        for link in soup.find_all('a', href=True):
            href = link['href']
            # Check if the link points to a PDF file
            if ".pdf" in href:
                # Handle relative and absolute URLs
                if href.startswith('http'):
                    pdf_links.append(href)
                else:
                    # Convert relative URL to absolute
                    pdf_links.append(self.base_url + href)
        
        print(f"✓ Found {len(pdf_links)} PDF link(s)")
        for i, link in enumerate(pdf_links, 1):
            print(f"  {i}. {link}")
        
        return pdf_links
    
    def read_pdf_pages(self, pdf_url: str) -> List[str]:
        """
        Step 3: Read PDF content page by page.
        
        Downloads a PDF from the given URL and extracts text content from each page.
        The PDF is processed in memory without saving to disk.
        
        Args:
            pdf_url (str): The URL of the PDF document to read
            
        Returns:
            List[str]: A list of strings, where each string is the text content of one page
            
        Raises:
            requests.exceptions.HTTPError: If the PDF download fails
            PyPDF2.errors.PdfReadError: If the PDF cannot be parsed
            
        Example:
            >>> pages = processor.read_pdf_pages("https://example.com/document.pdf")
            >>> print(f"PDF has {len(pages)} pages")
        """
        print(f"\n[3] Reading PDF: {pdf_url}")
        response = requests.get(pdf_url)
        response.raise_for_status()
        
        # Load PDF into memory
        pdf_file = BytesIO(response.content)
        pdf_reader = PyPDF2.PdfReader(pdf_file)
        
        pages = []
        # Extract text from each page
        for page_num in range(len(pdf_reader.pages)):
            page = pdf_reader.pages[page_num]
            text = page.extract_text()
            pages.append(text)
            print(f"  Page {page_num + 1}/{len(pdf_reader.pages)} extracted")
        
        print(f"✓ Extracted {len(pages)} page(s) from PDF")
        return pages
    
    def create_ci_alerts_from_page(self, page_content: str, pdf_url: str) -> List[CIAlert]:
        """
        Step 4: Use OpenAI to create multiple CIAlert records from page content.
        
        Sends the page content to OpenAI GPT-4o-mini to extract structured pharmaceutical
        data. The AI is prompted to identify ALL products/applications on the page and
        return them as separate CIAlert records.
        
        Args:
            page_content (str): The text content extracted from a PDF page
            pdf_url (str): The source URL of the PDF (used for attribution)
            
        Returns:
            List[CIAlert]: A list of validated CIAlert objects extracted from the page.
                          Returns empty list if no relevant data found or on error.
                          
        Notes:
            - Uses GPT-4o-mini model with temperature=0 for consistent results
            - Expects JSON response format with "alerts" array
            - Each alert is validated against the CIAlert Pydantic model
            - Invalid alerts are logged and skipped
            
        Example:
            >>> page_text = "Company A applied for Drug X on 01/01/2025..."
            >>> alerts = processor.create_ci_alerts_from_page(page_text, "https://...")
            >>> print(f"Found {len(alerts)} alerts")
        """
        # Construct detailed prompt for OpenAI
        prompt = f"""
Analyze the following pharmaceutical regulatory document page and extract ALL pharmaceutical products/applications mentioned.
Each product/application should become a separate CIAlert record.

Document Content:
{page_content}

Please extract and structure information for ALL products/applications found on this page. Return a JSON object with an "alerts" array.

For each product/application, create an object with these fields:
- date: The date mentioned in the document (format: DD/MM/YYYY), convert that to format like August 20, 2025
- company: The pharmaceutical company name
- item: The product/drug name
- item_class: The classification of the item (e.g., "Pharmaceutical", "Medical Device")
- category: The regulatory category (e.g., "Marketing Authorization", "Application", "Pending")
- event_type should be as "FIMEA Pending Marketing Authorization"
- confidence_score: Your confidence in the extraction accuracy (0.0-10.0)
- summary: A brief summary of the key information (2-3 sentences)
- source: "FIMEA"
- version: 1
- tags: List of relevant tags (e.g., ["pharmaceutical", "finland", "regulatory"])
- risk_flags: Any identified risk indicators (e.g., ["pending_approval", "new_drug"])
- is_critical: Boolean indicating if this is critical information
- url: The source PDF URL
- alert_type must be "FIMEA".

Return format:
{{
  "alerts": [
    {json.dumps(CIAlert.model_json_schema(), indent=2)},
    {json.dumps(CIAlert.model_json_schema(), indent=2)},
    ...
  ]
}}

If the page doesn't contain any relevant pharmaceutical information, return: {{"alerts": []}}
"""
        
        try:
            # Call OpenAI API
            response = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": "You are a pharmaceutical regulatory expert analyzing documents to extract structured CI alerts. Extract ALL products/applications mentioned on each page."},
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
                return []
            
            # Validate and create CIAlert objects
            alerts = []
            for alert_data in alerts_data:
                try:
                    # Add the PDF URL to each alert
                    alert_data['url'] = pdf_url
                    # Validate against Pydantic model
                    alert = CIAlert(**alert_data)
                    alerts.append(alert)
                except Exception as e:
                    print(f"  ⚠ Error validating alert: {e}")
                    continue
            
            return alerts
            
        except Exception as e:
            print(f"  ⚠ Error processing page with OpenAI: {e}")
            return []
    
    def process(self):
        """
        Main processing pipeline that orchestrates the entire workflow.
        
        Executes the complete CI alert extraction process:
        1. Reads the Fimea website content
        2. Extracts PDF links from the webpage
        3. For each PDF:
           - Downloads and reads the PDF page by page
           - Sends each page to OpenAI for data extraction
           - Validates and stores extracted alerts in the database
        
        The method provides detailed console output showing progress through each step
        and displays statistics on completion.
        
        Returns:
            None
            
        Side Effects:
            - Prints progress information to console
            - Inserts records into the database via CIAlertDB
            - Closes database connection on completion
            
        Example:
            >>> processor = CIAlertProcessor()
            >>> processor.process()
            ======================================================================
            CI ALERT PROCESSOR - Starting Pipeline
            ======================================================================
            [1] Reading website: https://fimea.fi/...
            ✓ Website content retrieved
            ...
        """
        print("=" * 70)
        print("CI ALERT PROCESSOR - Starting Pipeline")
        print("=" * 70)
        
        # Step 1: Read website
        html_content = self.read_website_content()
        
        # Step 2: Extract PDF links
        pdf_links = self.extract_pdf_links(html_content)
        
        if not pdf_links:
            print("\n⚠ No PDF links found on the page")
            return
        
        total_alerts = 0

        # Initialize database connection
        db = CIAlertDB()
        
        # Process each PDF
        for pdf_idx, pdf_url in enumerate(pdf_links, 1):
            print(f"\n{'=' * 70}")
            print(f"Processing PDF {pdf_idx}/{len(pdf_links)}")
            print(f"{'=' * 70}")
            
            try:
                # Step 3: Read PDF pages
                pages = self.read_pdf_pages(pdf_url)
                
                # Step 4 & 5: Process each page and save
                print(f"\n[4-5] Processing pages with OpenAI and saving to DB...")
                for page_idx, page_content in enumerate(pages, 1):
                    print(f"\n  Processing page {page_idx}/{len(pages)}...")
                    
                    # Extract alerts from page using OpenAI
                    alerts = self.create_ci_alerts_from_page(page_content, pdf_url)
                    
                    if alerts:
                        # Save each alert to database
                        for alert in alerts:
                            db.insert_alert(alert)
                            total_alerts += 1
                            print(f"  ✓ Alert saved: {alert.company} - {alert.item}")
                        print(f"  → Found {len(alerts)} alert(s) on this page")
                    else:
                        print(f"  ⊘ No relevant data found on this page")
                
            except Exception as e:
                print(f"  ✗ Error processing PDF {pdf_url}: {e}")
                continue
        
        # Display completion summary
        print(f"\n{'=' * 70}")
        print(f"PROCESSING COMPLETE")
        print(f"{'=' * 70}")
        print(f"Total alerts created and saved: {total_alerts}")
        
        # Close DB connection
        db.close()
        print("✅ Database connection closed.")


def main():
    """
    Entry point for the CI Alert Processor application.
    
    Initializes the CIAlertProcessor and runs the complete processing pipeline.
    This function is called when the script is run directly.
    
    Usage:
        python ci_alert_processor.py
        
    Example:
        >>> if __name__ == "__main__":
        ...     main()
    """
    # Initialize processor
    processor = CIAlertProcessor()
    
    # Run the pipeline
    processor.process()


if __name__ == "__main__":
    main()