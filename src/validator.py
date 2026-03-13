"""
MilitaryRedactionValidator — Weighted privacy scoring for military records.

Entity weights reflect the severity of a PII leak:
- NAME / SSN / SERVICE_NUM → Critical (1.0)
- DOB                      → High     (0.8)
- LOCATION / UNIT          → Medium   (0.5)
- DATE                     → Low      (0.3)

A score < 95% triggers a suggestion to upgrade to the JSL container.
"""

import json
from pathlib import Path


class MilitaryRedactionValidator:
    """Validates that all ground-truth PII has been redacted."""

    DEFAULT_WEIGHTS: dict[str, float] = {
        "NAME": 1.0,
        "SSN": 1.0,
        "SERVICE_NUM": 1.0,
        "DOB": 0.8,
        "LOCATION": 0.5,
        "UNIT": 0.5,
        "DATE": 0.3,
    }

    PASS_THRESHOLD = 95.0  # percent

    def __init__(self, weights: dict[str, float] | None = None):
        self.weights = weights or self.DEFAULT_WEIGHTS

    # ------------------------------------------------------------------
    # Core validation
    # ------------------------------------------------------------------
    def validate(
        self,
        raw_text: str,
        redacted_text: str,
        ground_truth_file: str | Path,
    ) -> tuple[dict, float]:
        """
        Compare redacted text against ground-truth PII values.

        Args:
            raw_text:          Original OCR output (unused here but kept for
                               future partial-match analysis).
            redacted_text:     Text after running through the RedactionWrapper.
            ground_truth_file: Path to JSON mapping entity types to values.

        Returns:
            (results_dict, privacy_score)

            results_dict = {
                "passed":   [entity_types that were properly removed],
                "failed":   [entity_types still found in redacted text],
                "warnings": [informational messages],
            }
            privacy_score = 0–100 (100 = perfect redaction).
        """
        truth = self._load_ground_truth(ground_truth_file)

        total_weight = 0.0
        leaked_weight = 0.0
        results: dict[str, list[str]] = {
            "passed": [],
            "failed": [],
            "warnings": [],
        }

        for entity_type, value in truth.items():
            weight = self.weights.get(entity_type, 0.5)
            total_weight += weight

            # Case-insensitive substring check
            if value.lower() in redacted_text.lower():
                leaked_weight += weight
                results["failed"].append(
                    f"CRITICAL LEAK: {entity_type} — \"{value}\" still present"
                )
            else:
                results["passed"].append(entity_type)

        if total_weight == 0:
            privacy_score = 100.0
        else:
            privacy_score = 100.0 - ((leaked_weight / total_weight) * 100.0)

        # JSL upgrade suggestion
        if privacy_score < self.PASS_THRESHOLD:
            results["warnings"].append(
                f"Privacy score {privacy_score:.2f}% is below the "
                f"{self.PASS_THRESHOLD}% threshold. "
                "Consider upgrading to the JSL Healthcare NLP container."
            )

        return results, privacy_score

    # ------------------------------------------------------------------
    # Pretty-print
    # ------------------------------------------------------------------
    def print_report(self, results: dict, privacy_score: float) -> None:
        """Print a human-readable validation report to stdout."""
        print("--- MILITARY PRIVACY VALIDATION ---")
        print(f"Overall Privacy Score: {privacy_score:.2f}%")

        if results["passed"]:
            print(f"  ✓ Passed: {', '.join(results['passed'])}")
        if results["failed"]:
            for fail in results["failed"]:
                print(f"  ✗ {fail}")
        if results["warnings"]:
            for warn in results["warnings"]:
                print(f"  ⚠ {warn}")

        status = "PASS" if privacy_score >= self.PASS_THRESHOLD else "FAIL"
        print(f"Status: {status}")

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _load_ground_truth(path: str | Path) -> dict[str, str]:
        path = Path(path)
        if not path.is_file():
            raise FileNotFoundError(f"Ground truth file not found: {path}")
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
