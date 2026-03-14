# Data Schema (gemini.md)

## Input Shape

### Pipeline Input (`main_orchestrator.py`)
```json
{
  "pdf_path": "string — path to scanned AWP/HAIMS/JLV PDF",
  "truth_file": "string | null — path to ground-truth PII JSON",
  "master_list": "string | null — path to va_master_list.json",
  "redaction_engine": "'presidio' | 'jsl'",
  "fuzzy_threshold": "int (0–100, default 85)"
}
```

### Ground Truth (`config/test_truth.json`)
```json
{
  "PII": {
    "NAME": "string",
    "SSN": "string (XXX-XX-XXXX)",
    "SERVICE_NUM": "string (e.g. RA12345678)",
    "DOB": "string (MM/DD/YYYY)",
    "LOCATION": "string",
    "UNIT": "string"
  },
  "CLAIMS": {
    "DC XXXX": {
      "condition": "string",
      "expected_evidence": ["string[] — keywords"],
      "caluza": {
        "diagnosis": "bool",
        "event": "bool",
        "nexus": "bool"
      }
    }
  }
}
```

### VA Master List Entry (`config/va_master_list.json`)
```json
{
  "DC XXXX": {
    "condition": "string — formal VA condition name",
    "keywords": ["string[] — symptom aliases and drug names"],
    "common_source": "string — AWP/HAIMS/JLV"
  }
}
```

## Output/Payload Shape

### Pipeline Output (returned by `run_pipeline()`)
```json
{
  "raw_text": "string — OCR-extracted text",
  "redacted_text": "string — PII-free text",
  "record_type": "'AWP' | 'HAIMS' | 'JLV' | 'UNKNOWN'",
  "privacy_score": "float (0–100)",
  "validation_results": {
    "passed": ["string[] — entity types removed"],
    "failed": ["string[] — entity types leaked"],
    "warnings": ["string[] — advisory messages"]
  },
  "claims": [
    {
      "dc_code": "string — e.g. 'DC 6260'",
      "condition": "string — e.g. 'Tinnitus'",
      "confidence": "int (0–100)",
      "matched_keyword": "string",
      "evidence_snippet": "string",
      "common_source": "string",
      "evidence_score": "int (0–100) — composite Caluza + Chronicity score",
      "evidence_grade": "'A' | 'B' | 'C' | 'D' | 'F'",
      "caluza": {
        "current_diagnosis": {"found": "bool", "confidence": "int", "snippet": "string"},
        "in_service_event":  {"found": "bool", "confidence": "int", "snippet": "string"},
        "medical_nexus":     {"found": "bool", "confidence": "int", "snippet": "string"}
      },
      "chronicity": {
        "dates_found": ["string[] — YYYY-MM-DD"],
        "span_months": "int",
        "is_chronic": "bool — true if span ≥ 6 months"
      },
      "evidence_gaps": ["string[] — actionable recommendations"],
      "page_numbers": ["string[] — source PDF page numbers where evidence found"],
      "is_chronic": "bool — true if found in 2+ records",
      "found_in": ["string[] — record filenames containing this claim"]
    }
  ],
  "rejected_claims": ["same shape as claims — filtered out by ContextValidator"],
  "report_text": "string — formatted plain-text report",
  "output_paths": {
    "cleaned_text": "string — path to saved redacted text",
    "report": "string — path to saved plain-text report",
    "html_report": "string — path to saved interactive HTML report"
  }
}
```

## Pipeline Input — Extended (Implemented)
```json
{
  "service_start": "string | null — Veteran service start date (YYYY-MM-DD), injected into ContextValidator + EvidenceValidator LLM prompts for in-service event detection",
  "service_end":   "string | null — Veteran service end date (YYYY-MM-DD)"
}
```

## Pipeline Input — Planned Extensions
```json
{
  "model": "string — Ollama model override (default: mistral-nemo:12b; 8GB fallback: mistral:7b)"
}
```

## Maintenance Log
- 2026-03-12: Initial schema defined for V1 pipeline.
- 2026-03-13: Added EvidenceValidator fields (evidence_score, evidence_grade, caluza, chronicity, evidence_gaps).
- 2026-03-13: Added page_numbers, is_chronic, found_in, rejected_claims, html_report output path.
- 2026-03-13: chronicity.dates_found scoped to ±500 char claim window (was document-level). service_start/service_end implemented and injected into LLM prompts.
- 2026-03-13: filter_claims() and score_claims() parallelized with ThreadPoolExecutor(max_workers=2, timeout=120s). Ollama concurrency limit on M1 Pro 16 GB with 12B model is effectively 1 inference/request; max_workers=2 is the safe ceiling.
- 2026-03-13: Expanded `test_truth.json` with `CLAIMS` object for medical ground truth.
