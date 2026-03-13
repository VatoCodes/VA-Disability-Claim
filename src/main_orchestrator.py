"""
main_orchestrator.py — End-to-end VA Claims Privacy Pipeline.

Usage:
    python -m src.main_orchestrator <pdf_path> [--truth <test_truth.json>]

Pipeline:
    1. Accept a scanned medical PDF
    2. Run DocTR to extract text (RecordIngestionManager)
    3. Pass text through the Redaction Wrapper (Presidio / JSL)
    4. Run the Validation Script against a ground-truth JSON
    5. Fuzzy-match redacted text against the VA Master List
    6. Output a final Veteran Claim Report
"""

import argparse
import os
import sys
from datetime import datetime
from pathlib import Path

# Resolve project root so imports work when run as a script
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.ingestion import RecordIngestionManager
from src.mapper import ClaimMapper
from src.redactor import RedactionWrapper
from src.report import VeteranReportGenerator
from src.validator import MilitaryRedactionValidator
from src.context_validator import ContextValidator


# ======================================================================
# Default paths (relative to project root)
# ======================================================================
DEFAULT_MASTER_LIST = PROJECT_ROOT / "config" / "va_master_list.json"
DEFAULT_TRUTH_FILE = PROJECT_ROOT / "config" / "test_truth.json"
OUTPUT_DIR = PROJECT_ROOT / "data" / "output"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"


def run_pipeline(
    pdf_path: str,
    truth_file: str | None = None,
    master_list: str | None = None,
    redaction_engine: str = "presidio",
    fuzzy_threshold: int = 85,
) -> dict:
    """
    Execute the full claims analysis pipeline.

    Args:
        pdf_path:          Path to the scanned medical PDF.
        truth_file:        Path to ground-truth PII JSON (optional).
        master_list:       Path to va_master_list.json (defaults to config/).
        redaction_engine:  "presidio" or "jsl".
        fuzzy_threshold:   Minimum fuzzy-match confidence (0–100).

    Returns:
        Dict with keys: raw_text, redacted_text, record_type,
        privacy_score, validation_results, claims, report_text,
        output_paths.
    """
    master_list = Path(master_list or DEFAULT_MASTER_LIST)
    truth_file = Path(truth_file) if truth_file else DEFAULT_TRUTH_FILE

    # Ensure output directories exist
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    base_name = Path(pdf_path).stem

    # ------------------------------------------------------------------
    # Step 1 — OCR Extraction & Record-Type Detection
    # ------------------------------------------------------------------
    print("\n[1/5] Extracting text via DocTR...")
    ingestion = RecordIngestionManager()
    raw_text, record_type = ingestion.process_document(pdf_path)
    print(f"      Detected record type: {record_type}")
    print(f"      Extracted {len(raw_text)} characters.")

    # ------------------------------------------------------------------
    # Step 2 — PII Redaction
    # ------------------------------------------------------------------
    print(f"\n[2/5] Redacting PII via {redaction_engine.upper()} engine...")
    redactor = RedactionWrapper(engine=redaction_engine)
    redacted_text = redactor.redact(raw_text)
    print(f"      Redacted text: {len(redacted_text)} characters.")

    # Save cleaned text
    cleaned_path = PROCESSED_DIR / f"{base_name}_cleaned_{timestamp}.txt"
    cleaned_path.write_text(redacted_text, encoding="utf-8")
    print(f"      Saved cleaned text → {cleaned_path}")

    # ------------------------------------------------------------------
    # Step 3 — Privacy Validation
    # ------------------------------------------------------------------
    privacy_score = 100.0
    validation_results = {"passed": [], "failed": [], "warnings": []}

    if truth_file.is_file():
        print(f"\n[3/5] Validating redaction against {truth_file.name}...")
        validator = MilitaryRedactionValidator()
        validation_results, privacy_score = validator.validate(
            raw_text, redacted_text, truth_file
        )
        validator.print_report(validation_results, privacy_score)

        if privacy_score < validator.PASS_THRESHOLD:
            print(
                "\n      ⚠ WARNING: Privacy score below threshold."
                " Consider enabling the JSL High-Accuracy container."
            )
    else:
        print(f"\n[3/5] Skipping validation — {truth_file} not found.")

    # ------------------------------------------------------------------
    # Step 4 — Clinical Mapping (Fuzzy Match to VA Master List)
    # ------------------------------------------------------------------
    print(f"\n[4/5] Mapping clinical text to VA Diagnostic Codes (threshold={fuzzy_threshold}%)...")
    mapper = ClaimMapper(master_list)
    
    # We pass a dict to enable chronicity tracking. In a real multi-file run, 
    # this dictionary would contain text from all ingested PDFs.
    records_dict = {f"{base_name} ({record_type})": redacted_text}
    claims = mapper.find_potential_claims(records_dict, threshold=fuzzy_threshold)
    
    print(f"      Found {len(claims)} potential claim(s).")
    chronic_count = sum(1 for c in claims if c.get('is_chronic', False))
    if chronic_count > 0:
        print(f"      Identified {chronic_count} chronic claim(s) spanning multiple records.")

    # ------------------------------------------------------------------
    # Step 4.5 — Contextual Claim Validation (LLM)
    # ------------------------------------------------------------------
    print("\n[4.5/5] Validating claim context via Local LLM...")
    validator_llm = ContextValidator()
    valid_claims, rejected_claims = validator_llm.filter_claims(claims)
    
    print(f"      Kept {len(valid_claims)} valid claim(s).")
    if rejected_claims:
        print(f"      Rejected {len(rejected_claims)} claim(s) (Negated/Family History).")

    # ------------------------------------------------------------------
    # Step 4.75 — Evidence Quality Scoring (Caluza Triangle + Chronicity)
    # ------------------------------------------------------------------
    print("\n[4.75/5] Scoring evidence quality (Caluza Triangle)...")
    from src.evidence_validator import EvidenceValidator
    evidence_validator = EvidenceValidator()
    scored_claims = evidence_validator.score_claims(valid_claims, redacted_text)

    strong = sum(1 for c in scored_claims if c.get("evidence_grade") in ("A", "B"))
    weak = sum(1 for c in scored_claims if c.get("evidence_grade") in ("D", "F"))
    print(f"      Strong evidence (A/B): {strong} | Weak (D/F): {weak}")

    # ------------------------------------------------------------------
    # Step 5 — Report Generation
    # ------------------------------------------------------------------
    print("\n[5/5] Generating Veteran Claim Report...")
    record_summary = {record_type: 1}
    generator = VeteranReportGenerator()
    report_text = generator.create_report(
        potential_claims=scored_claims,
        privacy_score=privacy_score,
        record_summary=record_summary,
        validation_results=validation_results,
    )

    report_path = OUTPUT_DIR / f"{base_name}_report_{timestamp}.txt"
    report_path.write_text(report_text, encoding="utf-8")
    print(f"      Saved report → {report_path}")

    # Generate interactive HTML report
    html_report = generator.create_html_report(
        potential_claims=scored_claims,
        privacy_score=privacy_score,
        record_summary=record_summary,
        validation_results=validation_results,
    )
    html_path = OUTPUT_DIR / f"{base_name}_report_{timestamp}.html"
    html_path.write_text(html_report, encoding="utf-8")
    print(f"      Saved HTML report → {html_path}")

    # Print the text report
    print("\n" + report_text)

    return {
        "raw_text": raw_text,
        "redacted_text": redacted_text,
        "record_type": record_type,
        "privacy_score": privacy_score,
        "validation_results": validation_results,
        "claims": scored_claims,
        "rejected_claims": rejected_claims,
        "report_text": report_text,
        "output_paths": {
            "cleaned_text": str(cleaned_path),
            "report": str(report_path),
            "html_report": str(html_path),
        },
    }


# ======================================================================
# CLI entry point
# ======================================================================
def main():
    parser = argparse.ArgumentParser(
        description="VA Claims Privacy Engine — Local Pipeline Orchestrator",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python -m src.main_orchestrator data/raw/my_haims_scan.pdf
  python -m src.main_orchestrator data/raw/awp_record.pdf --truth config/test_truth.json
  python -m src.main_orchestrator data/raw/jlv_report.pdf --engine jsl --threshold 80
        """,
    )
    parser.add_argument("pdf_path", help="Path to the scanned medical PDF.")
    parser.add_argument(
        "--truth",
        default=None,
        help="Path to ground-truth PII JSON. Default: config/test_truth.json",
    )
    parser.add_argument(
        "--master-list",
        default=None,
        help="Path to va_master_list.json. Default: config/va_master_list.json",
    )
    parser.add_argument(
        "--engine",
        choices=["presidio", "jsl"],
        default="presidio",
        help="Redaction engine to use. Default: presidio",
    )
    parser.add_argument(
        "--threshold",
        type=int,
        default=85,
        help="Fuzzy-match confidence threshold (0–100). Default: 85",
    )

    args = parser.parse_args()

    if not os.path.isfile(args.pdf_path):
        print(f"Error: File not found — {args.pdf_path}", file=sys.stderr)
        sys.exit(1)

    run_pipeline(
        pdf_path=args.pdf_path,
        truth_file=args.truth,
        master_list=args.master_list,
        redaction_engine=args.engine,
        fuzzy_threshold=args.threshold,
    )


if __name__ == "__main__":
    main()
