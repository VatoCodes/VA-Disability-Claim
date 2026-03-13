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
    service_start: str | None = None,
    service_end: str | None = None,
) -> dict:
    """
    Execute the full claims analysis pipeline.

    Args:
        pdf_path:          Path to the scanned medical PDF.
        truth_file:        Path to ground-truth PII JSON (optional).
        master_list:       Path to va_master_list.json (defaults to config/).
        redaction_engine:  "presidio" or "jsl".
        fuzzy_threshold:   Minimum fuzzy-match confidence (0–100).
        service_start:     Veteran's military service start date (e.g. "1998-06-01").
        service_end:       Veteran's military service end date (e.g. "2010-09-30").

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
    validator_llm = ContextValidator(service_start=service_start, service_end=service_end)
    valid_claims, rejected_claims = validator_llm.filter_claims(claims)
    
    print(f"      Kept {len(valid_claims)} valid claim(s).")
    if rejected_claims:
        print(f"      Rejected {len(rejected_claims)} claim(s) (Negated/Family History).")

    # ------------------------------------------------------------------
    # Step 4.75 — Evidence Quality Scoring (Caluza Triangle + Chronicity)
    # ------------------------------------------------------------------
    print("\n[4.75/5] Scoring evidence quality (Caluza Triangle)...")
    from src.evidence_validator import EvidenceValidator
    evidence_validator = EvidenceValidator(service_start=service_start, service_end=service_end)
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
# Multi-document pipeline
# ======================================================================
def run_multi_pipeline(
    pdf_paths: list[str],
    truth_file: str | None = None,
    master_list: str | None = None,
    redaction_engine: str = "presidio",
    fuzzy_threshold: int = 85,
    service_start: str | None = None,
    service_end: str | None = None,
) -> dict:
    """
    Run the full pipeline across multiple PDFs, merging claims by DC code
    and producing cross-file Caluza scoring.

    Args:
        pdf_paths:       List of paths to medical PDFs.
        truth_file:      Path to ground-truth PII JSON (optional).
        master_list:     Path to va_master_list.json (defaults to config/).
        redaction_engine: "presidio" or "jsl".
        fuzzy_threshold: Minimum fuzzy-match confidence (0–100).
        service_start:   Veteran's service start date (e.g. "1998-06-01").
        service_end:     Veteran's service end date (e.g. "2010-09-30").

    Returns:
        Dict with merged claims, combined redacted text, and output paths.
    """
    from src.evidence_validator import EvidenceValidator

    master_list = Path(master_list or DEFAULT_MASTER_LIST)
    truth_file_path = Path(truth_file) if truth_file else DEFAULT_TRUTH_FILE

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    # ------------------------------------------------------------------
    # Step 1 — Extract and redact each PDF; build records dict
    # ------------------------------------------------------------------
    records: dict[str, str] = {}
    record_summary: dict[str, int] = {}
    all_raw_texts: list[str] = []
    privacy_score = 100.0
    validation_results: dict = {"passed": [], "failed": [], "warnings": []}

    print(f"\n[MULTI] Processing {len(pdf_paths)} PDF(s)...")
    for pdf_path in pdf_paths:
        base_name = Path(pdf_path).stem
        print(f"\n  → {base_name}")

        ingestion = RecordIngestionManager()
        raw_text, record_type = ingestion.process_document(pdf_path)
        all_raw_texts.append(raw_text)
        print(f"     Record type: {record_type} | {len(raw_text)} chars")

        redactor = RedactionWrapper(engine=redaction_engine)
        redacted_text = redactor.redact(raw_text)

        cleaned_path = PROCESSED_DIR / f"{base_name}_cleaned_{timestamp}.txt"
        cleaned_path.write_text(redacted_text, encoding="utf-8")

        record_key = f"{base_name} ({record_type})"
        records[record_key] = redacted_text
        record_summary[record_type] = record_summary.get(record_type, 0) + 1

        # Privacy validation (use first truth file found)
        if truth_file_path.is_file():
            validator = MilitaryRedactionValidator()
            vr, ps = validator.validate(raw_text, redacted_text, truth_file_path)
            # Take the minimum privacy score across all documents
            if ps < privacy_score:
                privacy_score = ps
                validation_results = vr

    # ------------------------------------------------------------------
    # Step 2 — Clinical Mapping (across all records at once)
    # ------------------------------------------------------------------
    print(f"\n[MULTI] Mapping claims across all {len(records)} record(s)...")
    mapper = ClaimMapper(master_list)
    claims = mapper.find_potential_claims(records, threshold=fuzzy_threshold)
    print(f"  Found {len(claims)} unique claim(s) across all documents.")
    cross_file = sum(1 for c in claims if c.get("is_chronic", False))
    if cross_file:
        print(f"  {cross_file} claim(s) appear in 2+ documents (cross-file chronicity).")

    # ------------------------------------------------------------------
    # Step 3 — LLM Context Validation
    # ------------------------------------------------------------------
    print("\n[MULTI] Validating claim context via LLM...")
    validator_llm = ContextValidator(service_start=service_start, service_end=service_end)
    valid_claims, rejected_claims = validator_llm.filter_claims(claims)
    print(f"  Kept {len(valid_claims)} | Rejected {len(rejected_claims)}")

    # ------------------------------------------------------------------
    # Step 4 — Evidence Scoring with combined text
    # ------------------------------------------------------------------
    print("\n[MULTI] Scoring evidence quality (Caluza Triangle)...")
    combined_text = "\n\n".join(records.values())
    evidence_validator = EvidenceValidator(
        service_start=service_start, service_end=service_end
    )
    scored_claims = evidence_validator.score_claims(valid_claims, combined_text)
    strong = sum(1 for c in scored_claims if c.get("evidence_grade") in ("A", "B"))
    print(f"  Strong evidence (A/B): {strong} / {len(scored_claims)}")

    # ------------------------------------------------------------------
    # Step 5 — Report Generation
    # ------------------------------------------------------------------
    print("\n[MULTI] Generating combined report...")
    generator = VeteranReportGenerator()
    report_text = generator.create_report(
        potential_claims=scored_claims,
        privacy_score=privacy_score,
        record_summary=record_summary,
        validation_results=validation_results,
    )
    html_report = generator.create_html_report(
        potential_claims=scored_claims,
        privacy_score=privacy_score,
        record_summary=record_summary,
        validation_results=validation_results,
    )

    report_path = OUTPUT_DIR / f"multi_report_{timestamp}.txt"
    html_path = OUTPUT_DIR / f"multi_report_{timestamp}.html"
    report_path.write_text(report_text, encoding="utf-8")
    html_path.write_text(html_report, encoding="utf-8")
    print(f"  Saved report → {report_path}")
    print(f"  Saved HTML   → {html_path}")
    print("\n" + report_text)

    return {
        "redacted_texts": records,
        "record_summary": record_summary,
        "privacy_score": privacy_score,
        "validation_results": validation_results,
        "claims": scored_claims,
        "rejected_claims": rejected_claims,
        "report_text": report_text,
        "output_paths": {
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
    parser.add_argument(
        "--service-start",
        default=None,
        help="Veteran's service start date (e.g. 1998-06-01). Improves in-service event detection.",
    )
    parser.add_argument(
        "--service-end",
        default=None,
        help="Veteran's service end date (e.g. 2010-09-30). Improves in-service event detection.",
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
        service_start=args.service_start,
        service_end=args.service_end,
    )


if __name__ == "__main__":
    main()
