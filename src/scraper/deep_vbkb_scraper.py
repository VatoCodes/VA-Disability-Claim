import json
import re
import time
from pathlib import Path
import requests
from bs4 import BeautifulSoup
import argparse

class DeepVBKBScraper:
    def __init__(self, output_file="data/research/vbkb_knowledge_base.json"):
        self.base_url = "https://www.veteransbenefitskb.com"
        self.sitemap_url = f"{self.base_url}/sitemap.xml"
        self.headers = {
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
        }
        project_root = Path(__file__).resolve().parent.parent.parent
        self.output_file = project_root / output_file
        self.knowledge_base = {}

    def fetch_sitemap_urls(self):
        print(f"Fetching sitemap: {self.sitemap_url}")
        try:
            response = requests.get(self.sitemap_url, headers=self.headers, timeout=15)
            response.raise_for_status()
            
            # Simple regex to find <loc> tags in sitemap
            urls = re.findall(r'<loc>(.*?)</loc>', response.text)
            print(f"Found {len(urls)} URLs in sitemap.")
            return urls
        except Exception as e:
            print(f"Error fetching sitemap: {e}")
            return []

    def clean_text(self, soup):
        # Targeting the main content area of Squarespace blogs/articles
        main_content = soup.find('article') or soup.find('div', class_='sqs-block-content') or soup.find('main') or soup
        
        # Remove script and style elements
        for script_or_style in main_content(["script", "style", "nav", "footer", "header"]):
            script_or_style.decompose()

        # Get text, collapse whitespace
        text = main_content.get_text(separator=' ')
        lines = (line.strip() for line in text.splitlines())
        chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
        text = '\n'.join(chunk for chunk in chunks if chunk)
        return text

    def scrape_url(self, url):
        print(f"Scraping: {url}")
        try:
            response = requests.get(url, headers=self.headers, timeout=10)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.text, 'html.parser')
            title = soup.title.string if soup.title else "No Title"
            content = self.clean_text(soup)
            
            return {
                "title": title,
                "content": content,
                "scraped_at": time.strftime("%Y-%m-%d %H:%M:%S")
            }
        except Exception as e:
            print(f"  Error scraping {url}: {e}")
            return None

    def run(self, limit=None):
        urls = self.fetch_sitemap_urls()
        
        # Filter URLs to focus on knowledge areas (optional but recommended)
        # focus_areas = ['/ratingsindex', '/appeals', '/heart', '/move', '/blog-1-1']
        # urls = [u for u in urls if any(area in u for area in focus_areas)]
        
        if limit:
            urls = urls[:limit]
            print(f"Limiting scrape to {limit} pages.")

        for url in urls:
            data = self.scrape_url(url)
            if data:
                self.knowledge_base[url] = data
            time.sleep(1) # Polite delay

        self.save_results()

    def save_results(self):
        self.output_file.parent.mkdir(parents=True, exist_ok=True)
        with open(self.output_file, "w", encoding="utf-8") as f:
            json.dump(self.knowledge_base, f, indent=4, ensure_ascii=False)
        print(f"Successfully saved {len(self.knowledge_base)} pages to {self.output_file}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Deep VBKB Scraper")
    parser.add_argument("--limit", type=int, help="Limit the number of pages to scrape")
    args = parser.parse_args()

    scraper = DeepVBKBScraper()
    scraper.run(limit=args.limit)
