"""
ContextValidator - Local LLM-powered context classification.

This module takes a text snippet and a condition name, then queries
a local LLM (e.g., Ollama or a similar OpenAI-compatible API) to
classify the medical context as active, negated, family history, etc.,
in order to reduce false positives.
"""

import json
import urllib.request
import urllib.error
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed

logger = logging.getLogger(__name__)

class ContextValidator:
    """Validates the context of a condition mention using a local LLM."""

    # We use a JSON schema enforced prompt
    SYSTEM_PROMPT = """
You are an expert clinical data extractor assisting with VA Disability Claims.
Your task is to analyze a short medical text snippet and determine the clinical context of a specific mentioned condition.

Classify the mention into exactly one of the following categories:
1. ACTIVE_DIAGNOSIS: The patient currently has this condition, or it is a confirmed historical diagnosis of the patient.
2. NEGATED: The text explicitly states the patient DOES NOT have this condition (e.g., "denies asthma", "negative for diabetes").
3. FAMILY_HISTORY: The condition belongs to a family member, not the patient.
4. QUESTIONNAIRE/SCREENING: The text is part of a blank form or screening question, not a diagnosis.
5. UNCERTAIN: The context is too ambiguous to determine.
6. LAB_NEGATIVE: A laboratory test or diagnostic test result explicitly came back negative for this condition (e.g., "culture negative for cervicitis", "STI panel: negative", "lab results negative").

Return your analysis as a valid JSON object with the following schema:
{
  "category": "ACTIVE_DIAGNOSIS|NEGATED|FAMILY_HISTORY|QUESTIONNAIRE|UNCERTAIN|LAB_NEGATIVE",
  "reasoning": "A brief 1-sentence explanation of why"
}
"""

    def __init__(
        self,
        api_url: str = "http://localhost:11434/api/generate",
        model: str = "mistral-nemo:12b",
        service_start: str | None = None,
        service_end: str | None = None,
    ):
        """
        Initialize the Context Validator.
        Defaults to an Ollama local API endpoint.
        """
        self.api_url = api_url
        self.model = model
        self.service_start = service_start
        self.service_end = service_end

    def validate_claim(self, condition: str, snippet: str) -> dict:
        """
        Query the LLM to classify the context of the condition within the snippet.
        
        Args:
            condition: The formal VA condition name.
            snippet: The text snippet surrounding the matched keyword.
            
        Returns:
            A dictionary with 'category' and 'reasoning'.
        """
        service_context = ""
        if self.service_start or self.service_end:
            service_context = (
                f'\nVETERAN SERVICE DATES: '
                f'{self.service_start or "unknown"} to {self.service_end or "present"}'
                f'\nUse these dates to help identify in-service events when classifying the context.'
            )
        prompt = f'CONDITION MENTIONED: "{condition}"\nTEXT SNIPPET: "{snippet}"{service_context}\n'

        payload = {
            "model": self.model,
            "system": self.SYSTEM_PROMPT.strip(),
            "prompt": prompt,
            "stream": False,
            "format": "json"
        }

        try:
            req = urllib.request.Request(
                self.api_url, 
                data=json.dumps(payload).encode('utf-8'),
                headers={'Content-Type': 'application/json'}
            )
            with urllib.request.urlopen(req, timeout=120) as response:
                result = json.loads(response.read().decode('utf-8'))
                
                # The response 'response' field contains the generated JSON string
                if 'response' in result:
                    llm_json = json.loads(result['response'])
                    return {
                        "category": llm_json.get("category", "UNCERTAIN").upper(),
                        "reasoning": llm_json.get("reasoning", "Parsed from LLM")
                    }
                else:
                    return {"category": "UNCERTAIN", "reasoning": "Unexpected LLM API response structure."}
                    
        except (urllib.error.URLError, json.JSONDecodeError, KeyError, TimeoutError, OSError) as e:
            logger.warning(f"ContextValidator LLM call failed: {e}. Defaulting to ACTIVE_DIAGNOSIS.")
            # Fallback for when the local LLM is down or not installed
            return {
                "category": "ACTIVE_DIAGNOSIS", 
                "reasoning": f"LLM Unreachable ({e}). Assumed active to prevent false negatives."
            }

    def filter_claims(self, claims: list[dict], max_workers: int = 2) -> tuple[list[dict], list[dict]]:
        """
        Iterate over fuzzy-matched claims and validate them via LLM.
        LLM calls are executed concurrently using a thread pool.

        Returns:
            (valid_claims, rejected_claims)
        """
        if not claims:
            return [], []

        def _validate_one(claim: dict) -> dict:
            res = self.validate_claim(claim["condition"], claim["evidence_snippet"])
            claim["context_category"] = res["category"]
            claim["context_reasoning"] = res["reasoning"]
            return claim

        workers = min(max_workers, len(claims))
        with ThreadPoolExecutor(max_workers=workers) as executor:
            futures = {executor.submit(_validate_one, claim): i for i, claim in enumerate(claims)}
            results = [None] * len(claims)
            for future in as_completed(futures):
                idx = futures[future]
                results[idx] = future.result()

        valid = []
        rejected = []
        reject_categories = {"NEGATED", "FAMILY_HISTORY", "QUESTIONNAIRE", "QUESTIONNAIRE/SCREENING", "LAB_NEGATIVE"}
        for claim in results:
            if claim["context_category"] in reject_categories:
                rejected.append(claim)
            else:
                valid.append(claim)

        return valid, rejected
