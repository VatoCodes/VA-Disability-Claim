"""
VeteranReportGenerator — Final claim report builder.

Compiles potential claims, privacy scores, and record sources into
a clear, actionable plain-text report for the Veteran.
Supports both plain-text and interactive HTML output.
"""

import re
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

    # ------------------------------------------------------------------
    # HTML report generation
    # ------------------------------------------------------------------
    def create_html_report(
        self,
        potential_claims: list[dict],
        privacy_score: float,
        record_summary: dict[str, int],
        validation_results: dict | None = None,
    ) -> str:
        """
        Build an interactive HTML report with highlighted evidence.

        Same arguments as create_report(). Returns a self-contained HTML string.
        """
        total_docs = sum(record_summary.values())
        privacy_pass = privacy_score >= 95

        # Build claim cards
        claim_cards = ""
        if not potential_claims:
            claim_cards = '<p class="no-claims">No matches found based on current criteria (threshold: 85%).</p>'
        else:
            for i, claim in enumerate(potential_claims, 1):
                grade = claim.get("evidence_grade", "?")
                score = claim.get("evidence_score", "?")
                chronic = claim.get("is_chronic", False)

                # Caluza elements
                caluza = claim.get("caluza", {})
                caluza_rows = ""
                for key, label in [
                    ("current_diagnosis", "Current Diagnosis"),
                    ("in_service_event", "In-Service Event"),
                    ("medical_nexus", "Medical Nexus"),
                ]:
                    elem = caluza.get(key, {})
                    if elem.get("found"):
                        caluza_rows += (
                            f'<div class="caluza-item found">'
                            f'<span class="icon">&#10003;</span> {label} '
                            f'<span class="conf">({elem.get("confidence", 0)}%)</span>'
                            f'</div>'
                        )
                    else:
                        caluza_rows += (
                            f'<div class="caluza-item missing">'
                            f'<span class="icon">&#10007;</span> {label} '
                            f'<span class="conf">Not found</span>'
                            f'</div>'
                        )

                # Chronicity
                chrono = claim.get("chronicity", {})
                chrono_html = ""
                if chrono and chrono.get("span_months", 0) > 0:
                    earliest = chrono["dates_found"][0][:7] if chrono.get("dates_found") else "?"
                    latest = chrono["dates_found"][-1][:7] if chrono.get("dates_found") else "?"
                    chrono_html = (
                        f'<div class="detail-row">'
                        f'<span class="label">Chronicity:</span> '
                        f'{chrono["span_months"]} months ({earliest} &rarr; {latest})'
                        f'</div>'
                    )

                # Page numbers
                page_nums = claim.get("page_numbers", [])
                pages_html = ""
                if page_nums:
                    pages_str = ", ".join(str(p) for p in page_nums)
                    pages_html = (
                        f'<div class="detail-row">'
                        f'<span class="label">Source Page(s):</span> {pages_str}'
                        f'</div>'
                    )

                # Source
                if chronic:
                    source_html = (
                        f'<div class="detail-row">'
                        f'<span class="label">Found in:</span> '
                        f'{", ".join(claim.get("found_in", []))}'
                        f'</div>'
                    )
                else:
                    source_html = (
                        f'<div class="detail-row">'
                        f'<span class="label">Source Type:</span> '
                        f'{claim.get("common_source", "N/A")}'
                        f'</div>'
                    )

                # Evidence snippet with keyword highlighting
                snippet = claim.get("evidence_snippet", "")
                keyword = claim.get("matched_keyword", "")
                highlighted = self._highlight_keyword(snippet, keyword)

                # Evidence gaps
                gaps_html = ""
                gaps = claim.get("evidence_gaps", [])
                if gaps:
                    gap_items = "".join(f"<li>{self._escape(g)}</li>" for g in gaps)
                    gaps_html = (
                        f'<div class="gaps">'
                        f'<div class="gaps-title">Recommendations:</div>'
                        f'<ul>{gap_items}</ul>'
                        f'</div>'
                    )

                chronic_badge = '<span class="badge chronic">CHRONIC</span> ' if chronic else ""

                claim_cards += f"""
                <div class="claim-card" data-grade="{grade}">
                  <div class="card-header" onclick="this.parentElement.classList.toggle('open')">
                    <div class="card-title">
                      <span class="claim-num">#{i}</span>
                      {chronic_badge}
                      <strong>{self._escape(claim["condition"])}</strong>
                      <span class="dc-code">{self._escape(claim["dc_code"])}</span>
                    </div>
                    <div class="grade-badge grade-{grade.lower()}">{grade} <small>{score}/100</small></div>
                  </div>
                  <div class="card-body">
                    <div class="detail-row"><span class="label">Match Confidence:</span> {claim["confidence"]}%</div>
                    <div class="detail-row"><span class="label">Matched Keyword:</span> "{self._escape(keyword)}"</div>
                    <div class="caluza-triangle">{caluza_rows}</div>
                    {chrono_html}
                    {pages_html}
                    {source_html}
                    <div class="evidence-box">
                      <div class="evidence-label">Evidence:</div>
                      <div class="evidence-text">{highlighted}</div>
                    </div>
                    {gaps_html}
                  </div>
                </div>"""

        # Record source rows
        source_rows = ""
        for r_type, count in record_summary.items():
            source_rows += f"<tr><td>{self._escape(r_type)}</td><td>{count}</td></tr>"
        source_rows += f'<tr class="total"><td>TOTAL</td><td>{total_docs}</td></tr>'

        # Validation warnings
        validation_html = ""
        if validation_results and validation_results.get("failed"):
            fail_items = "".join(
                f"<li>{self._escape(f)}</li>" for f in validation_results["failed"]
            )
            validation_html = (
                f'<div class="validation-warning">'
                f'<strong>Redaction Issues:</strong><ul>{fail_items}</ul>'
                f'</div>'
            )

        privacy_class = "pass" if privacy_pass else "fail"
        privacy_status = (
            "PASS &mdash; Local redaction sufficient."
            if privacy_pass
            else "FAIL &mdash; Consider JSL Healthcare NLP upgrade."
        )

        return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>VA Disability Potential Report</title>
<style>
  :root {{
    --bg: #0f1117; --surface: #1a1d27; --border: #2a2d3a;
    --text: #e0e0e0; --text-dim: #8a8fa0; --accent: #5b8def;
    --pass: #4caf50; --fail: #ef5350; --warn: #ffa726;
    --grade-a: #4caf50; --grade-b: #66bb6a; --grade-c: #ffa726;
    --grade-d: #ff7043; --grade-f: #ef5350;
  }}
  * {{ margin: 0; padding: 0; box-sizing: border-box; }}
  body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, monospace;
         background: var(--bg); color: var(--text); line-height: 1.6; padding: 2rem; max-width: 900px; margin: 0 auto; }}
  h1 {{ color: var(--accent); font-size: 1.5rem; margin-bottom: 0.5rem; }}
  .meta {{ color: var(--text-dim); font-size: 0.85rem; margin-bottom: 1.5rem; }}
  .privacy-bar {{ padding: 0.75rem 1rem; border-radius: 6px; margin-bottom: 1rem; font-weight: 600; }}
  .privacy-bar.pass {{ background: rgba(76,175,80,0.15); border: 1px solid var(--pass); color: var(--pass); }}
  .privacy-bar.fail {{ background: rgba(239,83,80,0.15); border: 1px solid var(--fail); color: var(--fail); }}
  .validation-warning {{ background: rgba(255,167,38,0.1); border: 1px solid var(--warn); padding: 0.75rem 1rem;
                          border-radius: 6px; margin-bottom: 1rem; color: var(--warn); }}
  .validation-warning ul {{ margin-left: 1.5rem; margin-top: 0.25rem; }}
  .section-title {{ color: var(--accent); font-size: 1.1rem; margin: 1.5rem 0 0.75rem; border-bottom: 1px solid var(--border); padding-bottom: 0.25rem; }}
  table {{ width: 100%; border-collapse: collapse; margin-bottom: 1rem; }}
  td {{ padding: 0.35rem 0.75rem; border-bottom: 1px solid var(--border); }}
  tr.total td {{ font-weight: 700; border-top: 2px solid var(--border); }}
  .filters {{ display: flex; gap: 0.5rem; margin-bottom: 1rem; flex-wrap: wrap; }}
  .filters button {{ padding: 0.35rem 0.75rem; border-radius: 4px; border: 1px solid var(--border);
                     background: var(--surface); color: var(--text-dim); cursor: pointer; font-size: 0.8rem; }}
  .filters button.active {{ border-color: var(--accent); color: var(--accent); background: rgba(91,141,239,0.1); }}
  .claim-card {{ background: var(--surface); border: 1px solid var(--border); border-radius: 8px; margin-bottom: 0.75rem; overflow: hidden; }}
  .card-header {{ display: flex; justify-content: space-between; align-items: center; padding: 0.75rem 1rem; cursor: pointer; }}
  .card-header:hover {{ background: rgba(255,255,255,0.03); }}
  .card-title {{ display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap; }}
  .claim-num {{ color: var(--text-dim); font-size: 0.85rem; }}
  .dc-code {{ color: var(--text-dim); font-size: 0.8rem; }}
  .badge {{ font-size: 0.7rem; padding: 0.15rem 0.4rem; border-radius: 3px; font-weight: 600; text-transform: uppercase; }}
  .badge.chronic {{ background: rgba(91,141,239,0.2); color: var(--accent); }}
  .grade-badge {{ padding: 0.3rem 0.6rem; border-radius: 4px; font-weight: 700; font-size: 0.9rem; white-space: nowrap; }}
  .grade-badge small {{ font-weight: 400; font-size: 0.75rem; opacity: 0.8; }}
  .grade-a {{ background: rgba(76,175,80,0.2); color: var(--grade-a); }}
  .grade-b {{ background: rgba(102,187,106,0.2); color: var(--grade-b); }}
  .grade-c {{ background: rgba(255,167,38,0.2); color: var(--grade-c); }}
  .grade-d {{ background: rgba(255,112,67,0.2); color: var(--grade-d); }}
  .grade-f {{ background: rgba(239,83,80,0.2); color: var(--grade-f); }}
  .card-body {{ display: none; padding: 0.75rem 1rem; border-top: 1px solid var(--border); }}
  .claim-card.open .card-body {{ display: block; }}
  .detail-row {{ margin-bottom: 0.35rem; font-size: 0.9rem; }}
  .detail-row .label {{ color: var(--text-dim); }}
  .caluza-triangle {{ display: flex; gap: 0.75rem; margin: 0.5rem 0; flex-wrap: wrap; }}
  .caluza-item {{ font-size: 0.85rem; padding: 0.3rem 0.6rem; border-radius: 4px; }}
  .caluza-item.found {{ background: rgba(76,175,80,0.12); color: var(--pass); }}
  .caluza-item.missing {{ background: rgba(239,83,80,0.12); color: var(--fail); }}
  .caluza-item .icon {{ font-weight: 700; }}
  .caluza-item .conf {{ font-size: 0.75rem; opacity: 0.8; }}
  .evidence-box {{ margin-top: 0.5rem; }}
  .evidence-label {{ color: var(--text-dim); font-size: 0.85rem; margin-bottom: 0.25rem; }}
  .evidence-text {{ background: var(--bg); padding: 0.6rem 0.8rem; border-radius: 4px; font-size: 0.85rem;
                    line-height: 1.5; white-space: pre-wrap; word-break: break-word; border: 1px solid var(--border); }}
  .evidence-text mark {{ background: rgba(91,141,239,0.3); color: var(--text); padding: 0.1rem 0.2rem; border-radius: 2px; }}
  .gaps {{ margin-top: 0.5rem; background: rgba(255,167,38,0.08); border: 1px solid rgba(255,167,38,0.25);
           padding: 0.5rem 0.75rem; border-radius: 4px; }}
  .gaps-title {{ color: var(--warn); font-weight: 600; font-size: 0.85rem; margin-bottom: 0.25rem; }}
  .gaps ul {{ margin-left: 1.25rem; font-size: 0.85rem; }}
  .gaps li {{ margin-bottom: 0.2rem; }}
  .no-claims {{ color: var(--text-dim); font-style: italic; }}
  .disclaimer {{ margin-top: 2rem; padding: 1rem; background: var(--surface); border: 1px solid var(--border);
                 border-radius: 6px; font-size: 0.8rem; color: var(--text-dim); }}
</style>
</head>
<body>
  <h1>VA Disability Potential Report</h1>
  <div class="meta">
    Veteran: {self._escape(self.veteran_label)}<br>
    Generated: {self.report_date}
  </div>

  <div class="privacy-bar {privacy_class}">
    Privacy Score: {privacy_score:.2f}% &mdash; {privacy_status}
  </div>
  {validation_html}

  <div class="section-title">Record Sources Analyzed</div>
  <table>{source_rows}</table>

  <div class="section-title">Identified Potential Claims</div>
  <div class="filters">
    <button class="active" onclick="filterGrade('all', this)">All</button>
    <button onclick="filterGrade('A', this)">Grade A</button>
    <button onclick="filterGrade('B', this)">Grade B</button>
    <button onclick="filterGrade('C', this)">Grade C</button>
    <button onclick="filterGrade('D', this)">Grade D</button>
    <button onclick="filterGrade('F', this)">Grade F</button>
  </div>
  {claim_cards}

  <div class="disclaimer">
    <strong>Disclaimer:</strong> This report is generated by automated analysis and is NOT
    a substitute for professional legal or medical advice. All PII has been redacted locally.
    No data was transmitted to external servers.
  </div>

<script>
function filterGrade(grade, btn) {{
  document.querySelectorAll('.filters button').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  document.querySelectorAll('.claim-card').forEach(card => {{
    card.style.display = (grade === 'all' || card.dataset.grade === grade) ? '' : 'none';
  }});
}}
</script>
</body>
</html>"""

    # ------------------------------------------------------------------
    # HTML helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _escape(text: str) -> str:
        """Escape HTML special characters."""
        return (
            text.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;")
        )

    def _highlight_keyword(self, snippet: str, keyword: str) -> str:
        """Escape snippet and wrap keyword matches in <mark> tags."""
        escaped = self._escape(snippet)
        if not keyword:
            return escaped
        pattern = re.compile(re.escape(self._escape(keyword)), re.IGNORECASE)
        return pattern.sub(lambda m: f"<mark>{m.group(0)}</mark>", escaped)
