#!/usr/bin/env python3
"""
generates_keywords.py - LLM-powered keyword generation.

Iterates through `config/va_master_list.json` and uses the local 
Ollama LLM (llama3:latest) to generate 5-10 common layman terms or
medical abbreviations for each condition to improve the ClaimMapper's
fuzzy matching capabilities.
"""

import json
import urllib.request
import urllib.error
import logging
from pathlib import Path

# Try importing tqdm for a progress bar, fallback to basic logging
try:
    from tqdm import tqdm
except ImportError:
    tqdm = lambda x, **kwargs: x

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)

MASTER_LIST_PATH = Path(__file__).parent.parent / "config" / "va_master_list.json"
OLLAMA_API_URL = "http://localhost:11434/api/generate"
MODEL = "llama3:latest"

SYSTEM_PROMPT = """
You are an expert clinical coding assistant. Your task is to generate alternate names for VA disability conditions to aid in fuzzy text matching against doctors' notes.
For the given condition, return exactly a valid JSON object containing an array of 5 to 10 strings. These strings must be common layman terms, clinical shorthand, or medical abbreviations that a doctor or patient might use to refer to this condition in a medical chart.

Return your analysis as a valid JSON object with the following schema:
{
  "keywords": ["string", "string", "string"]
}
"""

def query_llm_for_keywords(condition: str) -> list[str]:
    """Query the local Ollama LLM for keywords for the given condition."""
    prompt = f'CONDITION: "{condition}"\n\nGenerate alternate names as requested.'
    
    payload = {
        "model": MODEL,
        "system": SYSTEM_PROMPT.strip(),
        "prompt": prompt,
        "stream": False,
        "format": "json"
    }
    
    try:
        req = urllib.request.Request(
            OLLAMA_API_URL, 
            data=json.dumps(payload).encode('utf-8'),
            headers={'Content-Type': 'application/json'}
        )
        with urllib.request.urlopen(req, timeout=15) as response:
            result = json.loads(response.read().decode('utf-8'))
            
            if 'response' in result:
                llm_json = json.loads(result['response'])
                return llm_json.get("keywords", [])
            else:
                logger.error(f"Unexpected API response for {condition}: {result}")
                return []
                
    except (urllib.error.URLError, json.JSONDecodeError, KeyError) as e:
        logger.error(f"LLM call failed for '{condition}': {e}")
        return []

def main():
    import argparse
    parser = argparse.ArgumentParser(description="Generate layman terms for VA condition codes.")
    parser.add_argument("--limit", type=int, help="Limit the number of conditions to process.")
    parser.add_argument("--start", type=int, default=0, help="Start processing from this index.")
    args = parser.parse_args()

    if not MASTER_LIST_PATH.exists():
        logger.error(f"Master list not found at: {MASTER_LIST_PATH}")
        return

    logger.info(f"Loading master list from {MASTER_LIST_PATH}")
    with open(MASTER_LIST_PATH, "r", encoding="utf-8") as f:
        master_list = json.load(f)

    changes_made = 0
    
    logger.info(f"Loaded {len(master_list)} diagnostic codes...")
    
    items_to_process = list(master_list.items())[args.start:]
    if args.limit:
        items_to_process = items_to_process[:args.limit]

    for dc_code, entry in tqdm(items_to_process, desc="Generating Keywords"):
        condition = entry.get("condition", "")
        if not condition:
            continue
            
        new_keywords = query_llm_for_keywords(condition)
        
        if not new_keywords:
            continue
            
        # Add new keywords, avoiding duplicates (case insensitive check)
        existing_lower = {k.lower() for k in entry.get("keywords", [])}
        added_for_this_dc = 0
        
        for nk in new_keywords:
            nk = nk.strip()
            if nk and nk.lower() not in existing_lower:
                entry.setdefault("keywords", []).append(nk)
                existing_lower.add(nk.lower())
                added_for_this_dc += 1
                changes_made += 1
                
        if added_for_this_dc > 0:
            logger.debug(f"Added {added_for_this_dc} keywords for {dc_code}: {condition}")

    if changes_made > 0:
        logger.info(f"Added {changes_made} new keywords total. Saving to {MASTER_LIST_PATH}")
        with open(MASTER_LIST_PATH, "w", encoding="utf-8") as f:
            json.dump(master_list, f, indent=4)
        logger.info("Save complete.")
    else:
        logger.info("No new keywords were added. No changes saved.")

if __name__ == "__main__":
    main()
