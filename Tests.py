import os
import requests
import re
import time
import json
from datetime import datetime, timedelta
from dateutil import parser
from urllib.parse import urljoin, urlparse
from bs4 import BeautifulSoup
import PyPDF2
import csv
import logging
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
import backoff

# Set up logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Load secrets from secrets.json
secrets_file = os.path.join(os.path.dirname(__file__), "secrets.json")
try:
    with open(secrets_file, 'r') as f:
        secrets = json.load(f)
    GOOGLE_API_KEY = secrets.get("GOOGLE_API_KEY")
    GOOGLE_CSE_ID = secrets.get("GOOGLE_CSE_ID")
except FileNotFoundError:
    logger.error(f"Secrets file not found at {secrets_file}. Please create secrets.json with GOOGLE_API_KEY and GOOGLE_CSE_ID.")
    exit(1)
except json.JSONDecodeError:
    logger.error(f"Invalid JSON format in {secrets_file}. Ensure it contains valid JSON.")
    exit(1)
except KeyError as e:
    logger.error(f"Missing key {e} in {secrets_file}. Ensure GOOGLE_API_KEY and GOOGLE_CSE_ID are defined.")
    exit(1)

# Define the keyword dictionary
keywords = {
    "General Tender and RFP Terms": [
        "Tender", "Request for Proposal", "Request for Quotation",
        "Request for Information", "Invitation to Bid", "Procurement",
        "Contract Opportunity", "Bid Notice", "Call for Proposals", "Expression of Interest",
        "Consultancy"
    ],
    "Big Data Keywords": [
        "Big Data", "Big Data Analytics", "Data Processing", 
        "Data Integration", "Data Architecture", "Data Lake",
        "Data Mining"
    ],
    "Data Warehousing Keywords": [
        "Data Warehouse", "Enterprise Data Warehouse", "ETL",
        "Extract, Transform, Load", "Data Storage Solutions", "Cloud Data Warehouse",
        "Data Warehouse Architecture", "Data Consolidation", "Data Modeling", "Data Warehouse Automation"
    ],
    "Data Analytics Keywords": [
        "Data Analytics", "Predictive Analytics", "Prescriptive Analytics", "Descriptive Analytics",
        "Data Visualization", "Data Insights", "Advanced Analytics", "Statistical Analysis",
        "Machine Learning"
    ],
    "Reporting Keywords": [
        "Business Reporting", "Data Reporting", "Reporting Tools", "Dashboard Development",
        "BI Reporting", "Performance Reporting", "Reporting", "Key Performance Indicator Reporting",
        "Automated Reporting", "Report Generation", "Data Visualization Tools", "Tableau",
        "Power BI", "QlikView"
    ],
    "Business Intelligence Keywords": [
        "Business Intelligence", "BI", "BI Solutions", "BI Platform", "Enterprise BI",
        "BI Implementation", "BI Consulting", "BI Dashboard", "Decision Support Systems",
        "BI Strategy", "Self-Service BI", "BI Tools", "Business Intelligence Software",
        "BI Analytics", "Data-Driven Business Solutions"
    ]
}

# Combine all keywords into a single list
all_keywords = []
for category in keywords.values():
    all_keywords.extend(category)

# Define the output directory
output_dir = r"D:\analytics_projects\tenders_scrapping\tenders"
os.makedirs(output_dir, exist_ok=True)

# Define date range (2 weeks back from current date)
end_date = datetime.now()
start_date = end_date - timedelta(weeks=2)

# CSV file to store results
csv_file = os.path.join(output_dir, "tender_results.csv")
csv_headers = ["File Name", "URL", "Title", "Publication Date", "Expiry Date", "Keywords Matched"]

# Function to check if a date is within the desired range
def is_date_in_range(date_str):
    try:
        parsed_date = parser.parse(date_str, fuzzy=True)
        return start_date <= parsed_date <= end_date
    except (ValueError, TypeError):
        return False

# Function to extract dates from text (PDF or web content)
def extract_dates(text):
    date_patterns = [
        r'\b\d{1,2}/\d{1,2}/\d{4}\b'