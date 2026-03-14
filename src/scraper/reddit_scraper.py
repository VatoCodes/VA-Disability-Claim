"""
Reddit Scraper — Scrape r/VeteransBenefits for evidence research.

Uses requests + BeautifulSoup to scrape subreddit pages.
Filters posts by keywords related to evidence, nexus, and denials.
Saves results as JSON for analysis.

Usage:
    python -m tools.reddit_scraper
"""

import json
import time
import csv
from pathlib import Path
from datetime import datetime

import requests
from bs4 import BeautifulSoup

# ======================================================================
# Config
# ======================================================================
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
OUTPUT_DIR = PROJECT_ROOT / "data" / "research"

SUBREDDITS = [
    "https://www.reddit.com/r/VeteransBenefits/search/?q=evidence&sort=top&t=all",
    "https://www.reddit.com/r/VeteransBenefits/search/?q=nexus+letter+example&sort=top&t=all",
    "https://www.reddit.com/r/VeteransBenefits/search/?q=my+nexus+letter&sort=top&t=all",
    "https://www.reddit.com/r/VeteransBenefits/search/?q=success+nexus&sort=top&t=all",
    "https://www.reddit.com/r/VeteransBenefits/search/?q=denial&sort=top&t=all",
    "https://www.reddit.com/r/VeteransBenefits/search/?q=caluza+triangle&sort=top&t=all",
    "https://www.reddit.com/r/VeteransBenefits/search/?q=C%26P+exam&sort=top&t=all",
    "https://www.reddit.com/r/VeteransBenefits/top/?t=all",
]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}

# Keywords to filter for relevant discussion text
EVIDENCE_KEYWORDS = [
    "nexus", "buddy statement", "dbq", "c&p", "denied", "denial",
    "increase", "secondary", "service connection", "evidence",
    "medical records", "stressor", "chronic", "diagnosis", "imo",
    "independent medical opinion", "rating", "appeal", "hlr",
    "supplemental", "caluza", "in-service", "current diagnosis",
    "medical nexus", "buddy letter", "lay statement", "vas",
    "service-connected", "favorable", "unfavorable",
]


def scrape_reddit() -> list[dict]:
    """
    Scrape r/VeteransBenefits pages for evidence-related posts.
    Returns a list of dicts with scraped post data.
    """
    all_data = []

    for url in SUBREDDITS:
        # Extract a label from the URL
        search_label = url.split("/")[-1] if "?" not in url.split("/")[-1] else url.split("q=")[1].split("&")[0] if "q=" in url else "top"
        print(f"Scraping: {search_label}...")

        try:
            res = requests.get(url, headers=HEADERS, timeout=10)
            res.raise_for_status()

            soup = BeautifulSoup(res.content, "html.parser")

            subreddit_data = {
                "search_term": search_label,
                "url": url,
                "title": soup.title.string if soup.title else "No title",
                "scraped_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            }

            # Collect topics from headings (h1-h4)
            topics = []
            for heading in soup.find_all(["h1", "h2", "h3", "h4"]):
                text = heading.get_text(strip=True)
                if text and len(text) > 3:
                    if any(kw in text.lower() for kw in EVIDENCE_KEYWORDS):
                        topics.append({
                            "title": text,
                            "type": "evidence_topic",
                        })

            # Collect discussion links and selftext
            discussions = []
            seen_urls = set()
            for link in soup.find_all("a", href=True):
                text = link.get_text(strip=True)
                href = link["href"]
                if text and len(text) > 1 and "comments" in href and href not in seen_urls:
                    seen_urls.add(href)
                    # Only keep posts with evidence-related keywords
                    if any(kw in text.lower() for kw in EVIDENCE_KEYWORDS):
                        # Attempt to find selftext snippet (Reddit search results often have a 'p' tag or specific class near the title)
                        parent = link.find_parent("div")
                        selftext = ""
                        if parent:
                            # Search for generic text blocks near the link
                            text_blocks = parent.find_all("p")
                            if text_blocks:
                                selftext = " ".join([p.get_text(strip=True) for p in text_blocks])

                        discussions.append({
                            "title": text[:200] + "..." if len(text) > 200 else text,
                            "selftext": selftext[:1000] if selftext else "", # Capture up to 1000 chars of the post body
                            "url": href if href.startswith("http") else f"https://www.reddit.com{href}",
                            "type": "discussion",
                        })

            subreddit_data["topics"] = topics
            subreddit_data["discussions"] = discussions
            all_data.append(subreddit_data)

            print(f"  Found {len(topics)} topics, {len(discussions)} discussions")
            time.sleep(2)  # Be polite to Reddit

        except Exception as e:
            print(f"  Error scraping {url}: {e}")

    return all_data


def save_scraped_data(data: list[dict], filename_json: str = "reddit_veterans_research.json"):
    """Save scraped data to JSON."""
    if not data:
        print("No data to save.")
        return

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    json_path = OUTPUT_DIR / filename_json

    try:
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        print(f"\nSaved JSON → {json_path}")
    except Exception as e:
        print(f"Error saving JSON: {e}")

    # Also save a CSV summary
    csv_path = OUTPUT_DIR / filename_json.replace(".json", ".csv")
    try:
        with open(csv_path, "w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["search_term", "type", "title", "url", "scraped_at"])
            for page_data in data:
                for topic in page_data.get("topics", []):
                    writer.writerow([
                        page_data["search_term"],
                        topic["type"],
                        topic["title"],
                        "",
                        page_data["scraped_at"],
                    ])
                for disc in page_data.get("discussions", []):
                    writer.writerow([
                        page_data["search_term"],
                        disc["type"],
                        disc["title"],
                        disc.get("url", ""),
                        page_data["scraped_at"],
                    ])
        print(f"Saved CSV → {csv_path}")
    except Exception as e:
        print(f"Error saving CSV: {e}")


def analyze_data(data: list[dict]):
    """Print a summary analysis of the scraped data."""
    all_titles = []
    for page in data:
        for t in page.get("topics", []):
            all_titles.append(t["title"].lower())
        for d in page.get("discussions", []):
            all_titles.append(d["title"].lower())

    combined = " ".join(all_titles)

    print("\n" + "=" * 60)
    print("  KEYWORD FREQUENCY ANALYSIS")
    print("=" * 60)
    for kw in sorted(EVIDENCE_KEYWORDS):
        count = combined.count(kw)
        if count > 0:
            print(f"  '{kw}': {count} mentions")

    print(f"\n  Total unique posts/topics collected: {len(all_titles)}")
    print("=" * 60)


# ======================================================================
# Main
# ======================================================================
if __name__ == "__main__":
    print("=" * 60)
    print("  Reddit Scraper — r/VeteransBenefits Evidence Research")
    print("=" * 60)

    data = scrape_reddit()

    if data:
        print("\nProcessing data...")
        total_topics = sum(len(p.get("topics", [])) for p in data)
        total_discussions = sum(len(p.get("discussions", [])) for p in data)
        print(f"  Total topics:      {total_topics}")
        print(f"  Total discussions: {total_discussions}")

        save_scraped_data(data)
        analyze_data(data)
    else:
        print("No data returned from scraper.")
