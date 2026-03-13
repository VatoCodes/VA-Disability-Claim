# Progress

## What was done
- Initialized Project Files and Directories
- Built complete V1 pipeline: 7 Python modules in `src/`
- Created 30-entry VA Master List boilerplate (`va_master_list.json`)
- Created test ground truth (`test_truth.json`)
- Wrote comprehensive unit test suite (30 tests)
- Created professional README.md for GitHub
- Defined formal data schema in `gemini.md`

### 2026-03-13: Deep Scraping & Insight Integration
- Migrated `tools/reddit_scraper.py` → `src/scraper/reddit_scraper.py` and updated logic.
- Built `src/scraper/deep_vbkb_scraper.py` — site-wide crawl via `sitemap.xml` (ratings, heart, appeals).
- Built `src/scraper/knowledge_processor.py` — synthesized VBKB + Reddit data into unified insights.
- Expanded `config/va_master_list.json` with 600+ new Diagnostic Codes from VBKB.
- Created automated insight reports in `data/research/knowledge_insights_summary.json`.

### 2026-03-13: DocTR Integration, Page Traceability & HTML Reports
- Installed DocTR (python-doctr[torch]) + PyMuPDF in primary `.venv` (Python 3.12).
- Added `page_numbers` field to claim dicts for precise source traceability.
- Built interactive HTML report: dark theme, collapsible cards, keyword `<mark>` highlighting, grade filters, XSS-safe.
- Ran full baseline on all 3 real PDFs:
  - **AWP** (144p, digital): 72 claims, 240K chars, 100% privacy
  - **JLV** (578p, digital): 44 claims, 353K chars, 100% privacy
  - **HAIMS** (48p, scanned OCR): 70 claims, 92K chars, 100% privacy
- All claims noisy without Ollama (ContextValidator/EvidenceValidator fallback to heuristics).

### 2026-03-13: Ollama Integration & Mistral:7b Baseline
- Installed Ollama (v0.17.7) and pulled `mistral:7b` (4.4 GB) on M1 Pro 16 GB.
- Updated default model in `src/context_validator.py` and `src/evidence_validator.py` from `llama3:latest` → `mistral:7b`.
- Fixed `TimeoutError` (uncaught `OSError` subclass) crashing the pipeline when Ollama was under concurrent load — added `TimeoutError, OSError` to except clauses in both validators.
- Increased `ContextValidator` LLM timeout from 10s → 60s to handle cold-start and queue latency.
- Re-ran full baseline on all 3 PDFs **with Ollama active** (mistral:7b):
  - **AWP** (144p, digital): 72 found → **67 valid, 5 rejected** (negated/questionnaire)
  - **JLV** (578p, digital): 44 found → **44 valid, 0 rejected** (clean clinical record)
  - **HAIMS** (48p, scanned): 70 found → **62 valid, 8 rejected** (screening form noise)
  - 13 total false positives eliminated vs heuristic baseline; privacy 100% all files.
- Pulled `mistral-nemo:12b` as the 16 GB-tier model for improved baseline (in progress).

## Errors
- Python 3.14 incompatible with spacy/pydantic v1 — resolved by using Python 3.12 `.venv`.
- DocTR OCR on handwritten HAIMS forms produces garbled text on cursive sections — inherent limitation.
- Record type detection shows UNKNOWN on OCR'd docs — header keywords not in first 1000 chars of garbled text.

## Tests
- 72/72 passed, 0 failed
- EvidenceValidator: 29 tests — date extraction, chronicity, heuristic Caluza, LLM fallback, gaps, grades, integration
- HTML Report: 4 tests — structure, claims rendering, privacy status, XSS escaping
- DocTR Ingestion: 4 tests — record type ID, native PDF, OCR fallback, full pipeline

## Results
- Full pipeline operational end-to-end on real scanned and digital PDFs.
- Ollama active with `mistral:7b`; LLM context filtering eliminating 13 false positives across 3 PDFs.
- All grades still F/D — expected: Caluza In-Service Event and Nexus elements are absent from single-document runs (those elements live in STRs, C&P exams, nexus letters not yet in pipeline).
- Chronicity calculation is document-level (not claim-level) — a known bug queued for fix.
- Next bottleneck: logic improvements (claim-level chronicity, service dates injection, expanded snippets, lab result negation) and `mistral-nemo:12b` model upgrade for better medical reasoning.
