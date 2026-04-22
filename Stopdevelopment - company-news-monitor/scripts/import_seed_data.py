#!/usr/bin/env python3
"""Import seed data from CSV and populate company database."""

import csv
import sys
import os
from datetime import datetime

# Add the parent directory to the path so we can import our modules
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from database.operations import add_company, update_company_info, get_all_companies
from database.schema import initialize_indexes

def clean_website_url(url):
    """Clean and normalize website URLs."""
    if not url or url.strip() == "":
        return None
    
    url = url.strip()
    # Add https:// if no protocol specified
    if not url.startswith(('http://', 'https://')):
        url = 'https://' + url
    
    return url

def create_company_description(target_market, ai_classification):
    """Create a concise company description from target market info."""
    if not target_market or target_market.strip() == "":
        return f"AI technology company in the {ai_classification} category."
    
    # Take the first sentence or first 200 characters of target market description
    description = target_market.strip()
    
    # If it's very long, truncate and summarize
    if len(description) > 300:
        # Take first sentence
        first_sentence = description.split('.')[0]
        if len(first_sentence) < 200 and first_sentence:
            description = first_sentence + "."
        else:
            description = description[:300] + "..."
    
    return description

def import_companies_from_csv(csv_file_path, max_companies=15):
    """Import companies from CSV file."""
    
    print(f"Importing companies from {csv_file_path}...")
    
    # Initialize database indexes
    print("Initializing database indexes...")
    initialize_indexes()
    
    # Clear existing companies first (for clean test)
    print("Clearing existing companies for clean test...")
    from database.operations import _get_collection
    companies_collection = _get_collection("companies")
    result = companies_collection.delete_many({})
    print(f"Removed {result.deleted_count} existing companies")
    
    imported_count = 0
    
    # Try different encodings
    encodings = ['utf-8', 'latin-1', 'cp1252', 'iso-8859-1']
    file_content = None
    
    for encoding in encodings:
        try:
            with open(csv_file_path, 'r', encoding=encoding) as file:
                file_content = file.read()
            print(f"Successfully read file with {encoding} encoding")
            break
        except UnicodeDecodeError:
            continue
    
    if file_content is None:
        raise Exception("Could not read CSV file with any supported encoding")
    
    # Parse the CSV content
    import io
    with io.StringIO(file_content) as file:
        # Use csv.DictReader to handle the CSV properly
        reader = csv.DictReader(file)
        
        for row in reader:
            if imported_count >= max_companies:
                break
                
            try:
                # Extract key fields
                organization_name = row.get('Organization Name', '').strip()
                participant_name = row.get('Participant: Participant Operating Name', '').strip()
                website = row.get('Website', '').strip()
                target_market = row.get('Target Market', '').strip()
                ai_classification = row.get('AI Journey Classification', '').strip()
                cohort_number = row.get('Cohort: Cohort Number', '').strip()
                cohort_start_date = row.get('Cohort: Cohort Start Date', '').strip()
                project_name = row.get('Project: Name', '').strip()
                
                # Use participant name if available, otherwise organization name
                company_name = participant_name if participant_name else organization_name
                
                if not company_name:
                    print(f"Skipping row with no company name")
                    continue
                
                # Clean website URL
                clean_website = clean_website_url(website)
                
                # Create description from target market
                description = create_company_description(target_market, ai_classification)
                
                # Create metadata
                metadata = {
                    'cohort_number': cohort_number,
                    'cohort_start_date': cohort_start_date,
                    'cohort_status': row.get('Cohort: Cohort Status', '').strip(),
                    'project_name': project_name,
                    'ai_journey_classification': ai_classification,
                    'organization_legal_name': row.get('Organization Legal Name', '').strip(),
                }
                
                print(f"Importing: {company_name}")
                print(f"  Website: {clean_website}")
                print(f"  Description: {description[:100]}...")
                
                # Add company to database
                company = add_company(company_name, metadata)
                company_id = company['_id']
                
                # Update description and website
                update_company_info(company_id, description=description, website=clean_website)
                
                imported_count += 1
                print(f"  ✓ Imported {company_name}")
                
            except Exception as e:
                print(f"Error importing company: {e}")
                continue
    
    print(f"\nSuccessfully imported {imported_count} companies")
    return imported_count

def verify_import():
    """Verify the imported companies."""
    print("\nVerifying imported companies...")
    companies = get_all_companies()
    
    print(f"Total companies in database: {len(companies)}")
    print("\nCompany details:")
    
    for i, company in enumerate(companies[:10]):  # Show first 10
        print(f"{i+1}. {company['name']}")
        print(f"   Description: {company.get('description', 'N/A')[:80]}...")
        print(f"   Website: {company.get('website', 'N/A')}")
        print(f"   Cohort: {company.get('metadata', {}).get('cohort_number', 'N/A')}")
        print()

if __name__ == "__main__":
    csv_file = "seed_data/seed_data.csv"
    
    if not os.path.exists(csv_file):
        print(f"Error: CSV file not found at {csv_file}")
        sys.exit(1)
    
    # Import all companies from CSV
    count = import_companies_from_csv(csv_file, max_companies=1044)
    
    # Verify import
    verify_import()
    
    print(f"\n✅ Import complete! {count} companies ready for research cycle.")