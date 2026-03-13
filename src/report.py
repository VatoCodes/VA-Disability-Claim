"""
VeteranReportGenerator — Final claim report builder.

Compiles potential claims, privacy scores, and record sources into
a clear, actionable plain-text report for the Veteran.
"""

from datetime import datetime


class VeteranReportGenerator:
    """Generates a formatted Potential Disability Report."""

    SEPARATOR = "=" * 60

    def __init__(self, veteran_label: str = "[REDACTED VETERAN]"):
        self.veteran_label = veteran_label
        self.report_date = datetime.now().strftime("%Y-%m-%d %H:%M")

    # ------------------------------------------------------------------
    # Report generation
    # ------------------------------------------------------------------
    def create_report(
        self,
        potential_claims: list[dict],
        privacy_score: float,
        record_summary: dict[str, int],
        validation_results: dict | None = None,
    ) -> str:
        """
        Build the final report text.

        Args:
            potential_claims:   Output from ClaimMapper.find_potential_claims()
            privacy_score:      Score from MilitaryRedactionValidator
            record_summary:     e.g. {"AWP": 1, "HAIMS": 5, "JLV": 1}
            validation_results: Optional dict with passed/failed/warnings

        Returns:
            Formatted plain-text report string.
        """
        lines: list[str] = []

        # Header
        lines.append(self.SEPARATOR)
        lines.append("  VA DISABILITY POTENTIAL REPORT")
        lines.append(self.SEPARATOR)
        lines.append(f"  Veteran:    {self.veteran_label}")
        lines.append(f"  Generated:  {self.report_date}")
        lines.append(f"  Privacy Score: {privacy_score:.2f}%")
        lines.append("")

        # Privacy status
        if privacy_score >= 95:
            lines.append("  ✓ PRIVACY STATUS: PASS — Local redaction sufficient.")
        else:
            lines.append(
                "  ✗ PRIVACY STATUS: FAIL — Consider JSL Healthcare NLP upgrade."
            )
        lines.append("")

        # Validation detail
        if validation_results:
            if validation_results.get("failed"):
                lines.append("  ⚠ REDACTION ISSUES:")
                for fail in validation_results["failed"]:
                    lines.append(f"    • {fail}")
                lines.append("")

        # Record sources
        lines.append(self.SEPARATOR)
        lines.append("  RECORD SOURCES ANALYZED")
        lines.append(self.SEPARATOR)
        total_docs = 0
        for r_type, count in record_summary.items():
            lines.append(f"    {r_type:>8}: {count} document(s)")
            total_docs += count
        lines.append(f"    {'TOTAL':>8}: {total_docs} document(s)")
        lines.append("")

        # Potential claims
        lines.append(self.SEPARATOR)
        lines.append("  IDENTIFIED POTENTIAL CLAIMS")
        lines.append(self.SEPARATOR)

        if not potential_claims:
            lines.append(
                "  No matches found based on current criteria (threshold: 85%)."
            )
        else:
            for i, claim in enumerate(potential_claims, 1):
                chronic_flag = "[CHRONIC] " if claim.get("is_chronic") else ""
                lines.append(f"  [{i}] {chronic_flag}{claim['condition']}")
                lines.append(f"      Diagnostic Code : {claim['dc_code']}")
                lines.append(f"      Match Confidence: {claim['confidence']}%")
                lines.append(
                    f"      Matched Keyword : \"{claim['matched_keyword']}\""
                )

                # Evidence grade (from EvidenceValidator)
                if "evidence_grade" in claim:
                    lines.append(
                        f"      Evidence Grade  : {claim['evidence_grade']} "
                        f"({claim.get('evidence_score', '?')}/100)"
                    )

                # Caluza Triangle status
                caluza = claim.get("caluza", {})
                if caluza:
                    for key, label in [
                        ("current_diagnosis", "Current Diagnosis"),
                        ("in_service_event", "In-Service Event"),
                        ("medical_nexus", "Medical Nexus"),
                    ]:
                        elem = caluza.get(key, {})
                        if elem.get("found"):
                            lines.append(
                                f"      ✓ {label:<20} ({elem.get('confidence', 0)}% confidence)"
                            )
                        else:
                            lines.append(f"      ✗ {label:<20} — Not found in records")

                # Chronicity details
                chrono = claim.get("chronicity", {})
                if chrono and chrono.get("span_months", 0) > 0:
                    earliest = chrono["dates_found"][0][:7] if chrono.get("dates_found") else "?"
                    latest = chrono["dates_found"][-1][:7] if chrono.get("dates_found") else "?"
                    lines.append(
                        f"      Chronicity      : Records span {chrono['span_months']} "
                        f"months ({earliest} → {latest})"
                    )

                # Source page traceability
                page_nums = claim.get("page_numbers", [])
                if page_nums:
                    pages_str = ", ".join(str(p) for p in page_nums)
                    lines.append(f"      Source Page(s)  : {pages_str}")

                # Show all records if chronic, otherwise just the common source type
                if claim.get("is_chronic"):
                    sources = ", ".join(claim["found_in"])
                    lines.append(f"      Found in Records: {sources}")
                else:
                    lines.append(
                        f"      Source Type     : {claim.get('common_source', 'N/A')}"
                    )
                if claim.get("evidence_snippet"):
                    lines.append(
                        f"      Evidence        : \"{claim['evidence_snippet']}\""
                    )

                # Evidence gap recommendations
                gaps = claim.get("evidence_gaps", [])
                if gaps:
                    lines.append("      ⚠ RECOMMENDATIONS:")
                    for gap in gaps:
                        lines.append(f"        • {gap}")

                lines.append("")

        # Footer
        lines.append(self.SEPARATOR)
        lines.append("  DISCLAIMER")
        lines.append(self.SEPARATOR)
        lines.append(
            "  This report is generated by automated analysis and is NOT"
        )
        lines.append(
            "  a substitute for professional legal or medical advice."
        )
        lines.append(
            "  All PII has been redacted locally. No data was transmitted"
        )
        lines.append("  to external servers.")
        lines.append(self.SEPARATOR)

        return "\n".join(lines)
