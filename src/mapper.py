"""
ClaimMapper — Fuzzy matching of clinical text to VA Diagnostic Codes.

Loads the nested va_master_list.json and iterates through symptom keywords
for each DC entry, using thefuzz.partial_ratio to score matches.
"""

import json
import re
from pathlib import Path

from thefuzz import fuzz


class ClaimMapper:
    """Maps PII-free clinical text to potential VA disability claims."""

    DEFAULT_THRESHOLD = 85  # minimum fuzzy score to flag a match

    def __init__(self, master_list_path: str | Path):
        """
        Args:
            master_list_path: Path to va_master_list.json.
        """
        self.master_list = self._load_master_list(master_list_path)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def find_potential_claims(
        self,
        cleaned_text: str | dict[str, str],
        threshold: int | None = None,
    ) -> list[dict]:
        """
        Scan cleaned clinical text for symptoms matching VA Diagnostic Codes.

        Args:
            cleaned_text: PII-redacted clinical text, or dict of {filename: text} for chronicity.
            threshold:    Minimum fuzzy-match score (0–100). Default 85.

        Returns:
            List of dicts, each containing:
              - dc_code:          Diagnostic Code (e.g. "DC 6260")
              - condition:        Formal condition name
              - confidence:       Best fuzzy-match score for this DC
              - matched_keyword:  The keyword that triggered the match
              - evidence_snippet: Surrounding text from the record
              - common_source:    Expected record type (AWP/HAIMS/JLV)
        """
        threshold = threshold or self.DEFAULT_THRESHOLD
        # Map to track which files a DC code appeared in (if list of dicts passed)
        # We can accept a single string (legacy) or a dict of {filename: text}
        multi_record_mode = isinstance(cleaned_text, dict)
        records = cleaned_text if multi_record_mode else {"record": cleaned_text}
        
        # Track aggregated matches
        aggregated_claims = {}

        for filename, text in records.items():
            text_lower = text.lower()
            
            for dc_code, entry in self.master_list.items():
                best_score = 0
                best_keyword = ""

                for keyword in entry["keywords"]:
                    score = fuzz.partial_ratio(keyword.lower(), text_lower)
                    if score > best_score:
                        best_score = score
                        best_keyword = keyword

                if best_score >= threshold:
                    snippet, page_num = self._extract_snippet(text, best_keyword)
                    evidence_prefix = f"[{filename} - Page {page_num}]" if page_num else f"[{filename}]"
                    
                    if dc_code not in aggregated_claims:
                        aggregated_claims[dc_code] = {
                            "dc_code": dc_code,
                            "condition": entry["condition"],
                            "confidence": best_score,
                            "matched_keyword": best_keyword,
                            "evidence_snippet": f"{evidence_prefix} {snippet}",
                            "common_source": entry.get("common_source", "UNKNOWN"),
                            "found_in": {filename},
                            "page_numbers": [page_num] if page_num and page_num != "?" else [],
                        }
                    else:
                        # Update confidence if higher
                        if best_score > aggregated_claims[dc_code]["confidence"]:
                            aggregated_claims[dc_code]["confidence"] = best_score
                            aggregated_claims[dc_code]["matched_keyword"] = best_keyword

                        # Add snippet to evidence
                        aggregated_claims[dc_code]["evidence_snippet"] += f"\n{evidence_prefix} {snippet}"
                        aggregated_claims[dc_code]["found_in"].add(filename)
                        if page_num and page_num != "?" and page_num not in aggregated_claims[dc_code]["page_numbers"]:
                            aggregated_claims[dc_code]["page_numbers"].append(page_num)

        # Convert back to list and calculate chronicity
        matches = []
        for claim in aggregated_claims.values():
            claim["is_chronic"] = len(claim["found_in"]) >= 2
            claim["found_in"] = list(claim["found_in"])
            matches.append(claim)

        # Sort by confidence descending
        matches.sort(key=lambda m: m["confidence"], reverse=True)
        return matches

    # ------------------------------------------------------------------
    # Evidence snippet extraction
    # ------------------------------------------------------------------
    @staticmethod
    def _extract_snippet(
        text: str, keyword: str, context_chars: int = 300
    ) -> tuple[str, str]:
        """Return the sentence or surrounding text where the keyword appears, and the page number."""
        pattern = re.compile(re.escape(keyword), re.IGNORECASE)
        match = pattern.search(text)
        if not match:
            return "", ""

        start = max(0, match.start() - context_chars)
        end = min(len(text), match.end() + context_chars)
        snippet = text[start:end].strip()

        # Extract page number by scanning backward from the keyword match
        page_pattern = re.compile(r"\[PAGE\s+(\d+)\]")
        pages = list(page_pattern.finditer(text[:match.start()]))
        page_num = pages[-1].group(1) if pages else "?"

        # Add ellipsis if truncated
        if start > 0:
            snippet = "..." + snippet
        if end < len(text):
            snippet = snippet + "..."

        return snippet, page_num

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _load_master_list(path: str | Path) -> dict:
        path = Path(path)
        if not path.is_file():
            raise FileNotFoundError(f"VA Master List not found: {path}")
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
