"""
EvidenceValidator — Caluza Triangle + Chronicity scoring for VA claims.

Evaluates the quality of evidence for each claim found by the ClaimMapper
by checking for the three Caluza Triangle elements (Current Diagnosis,
In-Service Event, Medical Nexus) via a local LLM, and by extracting
dates from the medical text to assess chronicity (6+ month span).

Usage:
    validator = EvidenceValidator()
    scored_claims = validator.score_claims(claims, redacted_text)
"""

import json
import re
import logging
import urllib.request
import urllib.error
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from collections import defaultdict

logger = logging.getLogger(__name__)


class EvidenceValidator:
    """Scores claim evidence quality using the Caluza Triangle and Chronicity."""

    # ------------------------------------------------------------------
    # Scoring weights (must sum to 1.0)
    # ------------------------------------------------------------------
    WEIGHT_DIAGNOSIS = 0.35
    WEIGHT_IN_SERVICE = 0.25
    WEIGHT_NEXUS = 0.25
    WEIGHT_CHRONICITY = 0.15

    # Grade thresholds
    GRADE_THRESHOLDS = [
        (85, "A"),
        (70, "B"),
        (55, "C"),
        (40, "D"),
        (0, "F"),
    ]

    # ------------------------------------------------------------------
    # LLM prompt for Caluza Triangle evaluation
    # ------------------------------------------------------------------
    SYSTEM_PROMPT = """
You are a VA disability claims evidence analyst. Your task is to evaluate a medical text snippet
for a specific condition and determine whether THREE elements of the Caluza Triangle are present.

For each element, determine if evidence exists and assign a confidence score (0-100):

1. CURRENT_DIAGNOSIS: Is there a formal, current medical diagnosis of this condition?
   Look for: diagnostic language, ICD codes, "diagnosed with", "assessment:", confirmed conditions.
   Score HIGH if explicit diagnosis. Score LOW if only symptoms mentioned without formal diagnosis.

2. IN_SERVICE_EVENT: Is there evidence linking this to military service?
   Look for: military bases, deployment, MOS/duty references, service dates, "during service",
   "active duty", combat exposure, training injuries, military equipment/vehicles.
   Score HIGH if explicit military context. Score LOW if no service connection mentioned.

3. MEDICAL_NEXUS: Is there language connecting the in-service event to the current condition?
   Look for: "due to", "as a result of", "caused by", "related to service", "at least as likely as not",
   "secondary to", causal medical opinions, nexus statements.
   Score HIGH if explicit causal language. Score LOW if no connection language.

Return your analysis as a valid JSON object:
{
  "current_diagnosis": {"found": true/false, "confidence": 0-100, "reasoning": "brief explanation"},
  "in_service_event": {"found": true/false, "confidence": 0-100, "reasoning": "brief explanation"},
  "medical_nexus": {"found": true/false, "confidence": 0-100, "reasoning": "brief explanation"}
}
"""

    # ------------------------------------------------------------------
    # Date patterns for Chronicity extraction
    # ------------------------------------------------------------------
    DATE_PATTERNS = [
        # MM/DD/YYYY or M/D/YYYY
        (r'\b(\d{1,2})/(\d{1,2})/(\d{4})\b', '%m/%d/%Y'),
        # YYYY-MM-DD
        (r'\b(\d{4})-(\d{2})-(\d{2})\b', '%Y-%m-%d'),
        # DD MMM YYYY (e.g., 15 Mar 2019)
        (r'\b(\d{1,2})\s+(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+(\d{4})\b', '%d %b %Y'),
        # MMM DD, YYYY (e.g., Mar 15, 2019)
        (r'\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+(\d{1,2}),?\s+(\d{4})\b', '%b %d %Y'),
        # Full month names
        (r'\b(\d{1,2})\s+(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{4})\b', '%d %B %Y'),
    ]

    CHRONIC_THRESHOLD_MONTHS = 6

    def __init__(
        self,
        api_url: str = "http://localhost:11434/api/generate",
        model: str = "mistral-nemo:12b",
        service_start: str | None = None,
        service_end: str | None = None,
    ):
        self.api_url = api_url
        self.model = model
        self.service_start = service_start
        self.service_end = service_end

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def score_claims(
        self, claims: list[dict], full_text: str, max_workers: int = 2
    ) -> list[dict]:
        """
        Score each claim for evidence quality.
        Caluza LLM calls are executed concurrently; chronicity is pure computation.

        Args:
            claims: List of claim dicts from ContextValidator (valid claims).
            full_text: The full redacted clinical text for date extraction.
            max_workers: Max concurrent LLM threads.

        Returns:
            Same list with added fields: evidence_score, evidence_grade,
            caluza, chronicity, evidence_gaps.
        """
        if not claims:
            return claims

        def _score_one(claim: dict) -> dict:
            # --- Caluza Triangle (LLM) ---
            caluza = self._evaluate_caluza(
                claim.get("condition", ""),
                claim.get("evidence_snippet", ""),
            )

            # --- Chronicity (pure computation — no LLM needed) ---
            keyword = claim.get("matched_keyword") or claim.get("condition", "")
            claim_window = self._extract_claim_window(full_text, keyword, window=500)
            claim_dates = self._extract_dates(claim_window)
            chronicity = self._evaluate_chronicity(claim_dates)

            # --- Composite score ---
            diag_score = caluza["current_diagnosis"]["confidence"] if caluza["current_diagnosis"]["found"] else 0
            service_score = caluza["in_service_event"]["confidence"] if caluza["in_service_event"]["found"] else 0
            nexus_score = caluza["medical_nexus"]["confidence"] if caluza["medical_nexus"]["found"] else 0
            chrono_score = 100 if chronicity["is_chronic"] else (
                min(chronicity["span_months"] / self.CHRONIC_THRESHOLD_MONTHS * 100, 100)
                if chronicity["span_months"] > 0 else 0
            )

            evidence_score = round(
                diag_score * self.WEIGHT_DIAGNOSIS
                + service_score * self.WEIGHT_IN_SERVICE
                + nexus_score * self.WEIGHT_NEXUS
                + chrono_score * self.WEIGHT_CHRONICITY
            )

            claim["evidence_score"] = evidence_score
            claim["evidence_grade"] = self._score_to_grade(evidence_score)
            claim["caluza"] = {
                "current_diagnosis": {
                    "found": caluza["current_diagnosis"]["found"],
                    "confidence": caluza["current_diagnosis"]["confidence"],
                    "snippet": caluza["current_diagnosis"].get("reasoning", ""),
                },
                "in_service_event": {
                    "found": caluza["in_service_event"]["found"],
                    "confidence": caluza["in_service_event"]["confidence"],
                    "snippet": caluza["in_service_event"].get("reasoning", ""),
                },
                "medical_nexus": {
                    "found": caluza["medical_nexus"]["found"],
                    "confidence": caluza["medical_nexus"]["confidence"],
                    "snippet": caluza["medical_nexus"].get("reasoning", ""),
                },
            }
            claim["chronicity"] = chronicity
            claim["evidence_gaps"] = self._identify_gaps(caluza, chronicity)
            return claim

        workers = min(max_workers, len(claims))
        with ThreadPoolExecutor(max_workers=workers) as executor:
            futures = {executor.submit(_score_one, claim): i for i, claim in enumerate(claims)}
            results = [None] * len(claims)
            for future in as_completed(futures):
                idx = futures[future]
                results[idx] = future.result()

        return results

    # ------------------------------------------------------------------
    # Caluza Triangle — LLM evaluation
    # ------------------------------------------------------------------
    def _evaluate_caluza(self, condition: str, snippet: str) -> dict:
        """Query the local LLM to evaluate the Caluza Triangle elements."""
        service_context = ""
        if self.service_start or self.service_end:
            service_context = (
                f'\nVETERAN SERVICE DATES: '
                f'{self.service_start or "unknown"} to {self.service_end or "present"}'
                f'\nDates within this range should be treated as potential in-service events.'
            )
        prompt = (
            f'CONDITION: "{condition}"\n'
            f'MEDICAL TEXT SNIPPET:\n"""\n{snippet}\n"""\n'
            f'{service_context}'
        )

        payload = {
            "model": self.model,
            "system": self.SYSTEM_PROMPT.strip(),
            "prompt": prompt,
            "stream": False,
            "format": "json",
        }

        try:
            req = urllib.request.Request(
                self.api_url,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=120) as response:
                result = json.loads(response.read().decode("utf-8"))

                if "response" in result:
                    llm_json = json.loads(result["response"])
                    return self._normalize_caluza_response(llm_json)

        except (urllib.error.URLError, json.JSONDecodeError, KeyError, TimeoutError, OSError) as e:
            logger.warning(
                f"EvidenceValidator LLM call failed: {e}. Using heuristic fallback."
            )

        # Fallback: use keyword heuristics when LLM is unavailable
        return self._heuristic_caluza(condition, snippet)

    def _normalize_caluza_response(self, llm_json: dict) -> dict:
        """Ensure LLM response has the expected structure."""
        default_element = {"found": False, "confidence": 0, "reasoning": "Not evaluated"}

        result = {}
        for key in ["current_diagnosis", "in_service_event", "medical_nexus"]:
            element = llm_json.get(key, default_element)
            if isinstance(element, dict):
                result[key] = {
                    "found": bool(element.get("found", False)),
                    "confidence": min(100, max(0, int(element.get("confidence", 0)))),
                    "reasoning": str(element.get("reasoning", "")),
                }
            else:
                result[key] = dict(default_element)

        return result

    def _heuristic_caluza(self, condition: str, snippet: str) -> dict:
        """
        Keyword-based fallback when the LLM is unreachable.
        Less accurate but ensures the pipeline doesn't crash.
        """
        text = snippet.lower()

        # Current Diagnosis heuristics
        diagnosis_keywords = [
            "diagnosed", "diagnosis", "assessment:", "impression:",
            "icd", "confirmed", condition.lower(),
        ]
        diag_found = any(kw in text for kw in diagnosis_keywords)

        # In-Service Event heuristics
        service_keywords = [
            "fort ", "base ", "deployment", "active duty", "service",
            "military", "combat", "mos", "stationed", "flightline",
            "duty", "training", "enlisted", "veteran",
        ]
        service_found = any(kw in text for kw in service_keywords)

        # Medical Nexus heuristics
        nexus_keywords = [
            "due to", "as a result of", "caused by", "related to",
            "secondary to", "at least as likely", "nexus",
            "service-connected", "aggravated by",
        ]
        nexus_found = any(kw in text for kw in nexus_keywords)

        return {
            "current_diagnosis": {
                "found": diag_found,
                "confidence": 60 if diag_found else 0,
                "reasoning": "Heuristic fallback (LLM unavailable)",
            },
            "in_service_event": {
                "found": service_found,
                "confidence": 60 if service_found else 0,
                "reasoning": "Heuristic fallback (LLM unavailable)",
            },
            "medical_nexus": {
                "found": nexus_found,
                "confidence": 60 if nexus_found else 0,
                "reasoning": "Heuristic fallback (LLM unavailable)",
            },
        }

    # ------------------------------------------------------------------
    # Chronicity — Date extraction and span analysis
    # ------------------------------------------------------------------
    def _extract_claim_window(self, text: str, keyword: str, window: int = 500) -> str:
        """
        Return text within ±window chars of the first occurrence of keyword.
        Returns empty string if keyword is not found.
        """
        if not keyword:
            return text
        pattern = re.compile(re.escape(keyword), re.IGNORECASE)
        match = pattern.search(text)
        if not match:
            return ""
        start = max(0, match.start() - window)
        end = min(len(text), match.end() + window)
        return text[start:end]

    def _extract_dates(self, text: str) -> list[datetime]:
        """Extract all recognizable dates from the clinical text."""
        dates = []

        for pattern, fmt in self.DATE_PATTERNS:
            for match in re.finditer(pattern, text, re.IGNORECASE):
                try:
                    date_str = match.group(0).replace(",", "")
                    # Normalize the format string for parsing
                    parsed = datetime.strptime(date_str, fmt)
                    # Sanity check: dates should be in a reasonable range
                    if 1950 <= parsed.year <= 2030:
                        dates.append(parsed)
                except ValueError:
                    continue

        # Deduplicate and sort
        unique_dates = sorted(set(dates))
        return unique_dates

    def _evaluate_chronicity(self, dates: list[datetime]) -> dict:
        """
        Determine if dates span 6+ months (establishing chronicity).
        """
        if len(dates) < 2:
            return {
                "dates_found": [d.strftime("%Y-%m-%d") for d in dates],
                "span_months": 0,
                "is_chronic": False,
            }

        earliest = min(dates)
        latest = max(dates)
        span_months = (latest.year - earliest.year) * 12 + (latest.month - earliest.month)

        return {
            "dates_found": [d.strftime("%Y-%m-%d") for d in dates],
            "span_months": span_months,
            "is_chronic": span_months >= self.CHRONIC_THRESHOLD_MONTHS,
        }

    # ------------------------------------------------------------------
    # Gap identification
    # ------------------------------------------------------------------
    @staticmethod
    def _identify_gaps(caluza: dict, chronicity: dict) -> list[str]:
        """Generate actionable recommendations for missing evidence elements."""
        gaps = []

        if not caluza["current_diagnosis"]["found"]:
            gaps.append(
                "No current diagnosis documented — obtain a formal diagnosis "
                "from a VA or private physician, or submit a completed DBQ."
            )

        if not caluza["in_service_event"]["found"]:
            gaps.append(
                "No in-service event documented — consider buddy statements, "
                "service treatment records (STRs), or deployment records."
            )

        if not caluza["medical_nexus"]["found"]:
            gaps.append(
                "No medical nexus found — a nexus letter from a qualified "
                "medical provider stating the condition is 'at least as likely "
                "as not' related to service is recommended."
            )

        if not chronicity["is_chronic"]:
            if chronicity["span_months"] == 0:
                gaps.append(
                    "No date range established — records from multiple time "
                    "periods (6+ months apart) strengthen chronicity."
                )
            else:
                gaps.append(
                    f"Records span only {chronicity['span_months']} month(s) — "
                    f"6+ months of documented treatment strengthens chronicity."
                )

        return gaps

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _score_to_grade(self, score: int) -> str:
        """Convert a 0-100 score to a letter grade."""
        for threshold, grade in self.GRADE_THRESHOLDS:
            if score >= threshold:
                return grade
        return "F"
