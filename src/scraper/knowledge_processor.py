import json
from pathlib import Path
from collections import Counter
import re

class KnowledgeProcessor:
    def __init__(self, 
                 vbkb_file="data/research/vbkb_knowledge_base.json",
                 reddit_file="data/research/reddit_veterans_research.json",
                 master_list_file="config/va_master_list.json"):
        self.project_root = Path(__file__).resolve().parent.parent.parent
        self.vbkb_path = self.project_root / vbkb_file
        self.reddit_path = self.project_root / reddit_file
        self.master_list_path = self.project_root / master_list_file
        
        self.vbkb_data = self._load_json(self.vbkb_path)
        self.reddit_data = self._load_json(self.reddit_path)
        self.master_list = self._load_json(self.master_list_path)

    def _load_json(self, path):
        if path.is_file():
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        return {}

    def extract_reddit_keywords(self):
        """Extract frequently mentioned terms from Reddit discussions."""
        keywords = []
        if isinstance(self.reddit_data, list):
            for entry in self.reddit_data:
                for topic in entry.get("topics", []):
                    keywords.extend(topic["title"].lower().split())
                for disc in entry.get("discussions", []):
                    keywords.extend(disc["title"].lower().split())
        
        # Filter for meaningful words (simple stopword removal)
        stopwords = {'the', 'a', 'is', 'and', 'to', 'for', 'of', 'in', 'on', 'with', 'my', 'i', 'was'}
        filtered = [w for w in keywords if w not in stopwords and len(w) > 3]
        return Counter(filtered).most_common(50)

    def suggest_nexus_tips(self):
        """Find common 'Nexus' or 'Nexus Letter' mentions in VBKB or Reddit."""
        tips = []
        # Search Reddit
        if isinstance(self.reddit_data, list):
            for entry in self.reddit_data:
                for disc in entry.get("discussions", []):
                    # Check title and the new selftext field
                    if "nexus" in disc.get("title", "").lower() or "nexus" in disc.get("selftext", "").lower():
                        # If selftext is present and contains nexus, prefer that snippet
                        if "nexus" in disc.get("selftext", "").lower():
                            snippet = "..." + disc["selftext"][:100].replace('\n', ' ') + "..."
                            tips.append(f"Reddit: {disc['title']} - {snippet}")
                        else:
                            tips.append(f"Reddit: {disc['title']}")
        
        # Search VBKB
        for url, data in self.vbkb_data.items():
            content = data.get("content", "").lower()
            if "nexus" in content:
                # Extract sentence containing nexus
                sentences = content.split('.')
                for s in sentences:
                    if "nexus" in s:
                        tips.append(f"VBKB ({url.split('/')[-1]}): {s.strip()}")
        
        return list(set(tips))[:10]

    def process_insights(self):
        print("--- Knowledge Synthesis ---")
        common_terms = self.extract_reddit_keywords()
        print(f"Top Reddit Growth Terms: {[t[0] for t in common_terms[:10]]}")
        
        nexus_tips = self.suggest_nexus_tips()
        print(f"Found {len(nexus_tips)} potential Nexus/Evidence tips.")
        
        # Potential future logic: Update master list keywords automatically
        # for now, we just log findings for validation.
        
        return {
            "top_keywords": common_terms,
            "nexus_tips": nexus_tips
        }

if __name__ == "__main__":
    processor = KnowledgeProcessor()
    insights = processor.process_insights()
    
    # Save a summary report
    output_report = Path(__file__).resolve().parent.parent.parent / "data/research/knowledge_insights_summary.json"
    with open(output_report, "w", encoding="utf-8") as f:
        json.dump(insights, f, indent=4)
    print(f"Insights report saved to {output_report}")
