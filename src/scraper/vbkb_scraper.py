import json
import re
from pathlib import Path
import requests
from bs4 import BeautifulSoup

def scrape_vbkb_master_list():
    url = "https://www.veteransbenefitskb.com/masterlist"
    print(f"Fetching {url}...")
    headers = {
        'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)'
    }
    response = requests.get(url, headers=headers)
    response.raise_for_status()

    soup = BeautifulSoup(response.text, 'html.parser')
    
    condition_map = {}
    
    # The list elements are generally in the main content. We can just scan all <a> tags.
    for a in soup.find_all('a', href=True):
        href = a['href']
        text = a.get_text(strip=True)
        
        # Look for 4 digits after a hash symbol
        match = re.search(r'#(\d{4})$', href)
        if match and text:
            dc_code = f"DC {match.group(1)}"
            clean_text = text.replace('\u2019', "'").replace('\u201c', '"').replace('\u201d', '"')
            lower_text = clean_text.lower()
            
            # Skip empty or single-character links like "A", "B", "C" from the navigation
            if len(clean_text) <= 1:
                continue
                
            if dc_code not in condition_map:
                condition_map[dc_code] = {
                    "condition": clean_text,
                    "keywords": [lower_text],
                    "common_source": "VBKB Scraper"
                }
            else:
                # Add as an alternate keyword if not already present
                if lower_text not in condition_map[dc_code]["keywords"]:
                    condition_map[dc_code]["keywords"].append(lower_text)

    return condition_map

def merge_with_existing_list(new_data, filepath):
    path = Path(filepath)
    if path.is_file():
        with open(path, "r", encoding="utf-8") as f:
            existing_data = json.load(f)
    else:
        existing_data = {}

    print(f"Loaded {len(existing_data)} existing conditions from boilerplate.")
    
    added_count = 0
    updated_count = 0

    for dc, new_entry in new_data.items():
        if dc in existing_data:
            # Update keywords of existing entry
            existing_keywords = set(k.lower() for k in existing_data[dc]["keywords"])
            for kw in new_entry["keywords"]:
                if kw not in existing_keywords:
                    existing_data[dc]["keywords"].append(kw.lower())
                    existing_keywords.add(kw.lower())
                    updated_count += 1
        else:
            # Add entirely new entry
            existing_data[dc] = new_entry
            added_count += 1

    print(f"Added {added_count} completely new diagnostic codes.")
    print(f"Added {updated_count} new keywords/aliases to existing codes.")
    print(f"Total diagnostic codes in master list now: {len(existing_data)}")

    # Sort the dictionary keys so it's organized alphabetically by DC code
    sorted_data = dict(sorted(existing_data.items()))

    # Ensure parent directories exist
    path.parent.mkdir(parents=True, exist_ok=True)
    
    with open(path, "w", encoding="utf-8") as f:
        json.dump(sorted_data, f, indent=4)
        
    print(f"Successfully saved to {filepath}")

if __name__ == "__main__":
    # Adjust path if script is run from project root vs src/scraper directory
    project_root = Path(__file__).resolve().parent.parent.parent
    master_list_path = project_root / "config" / "va_master_list.json"
    
    scraped_data = scrape_vbkb_master_list()
    print(f"Scraped {len(scraped_data)} unique diagnostic codes from VBKB.")
    merge_with_existing_list(scraped_data, master_list_path)
