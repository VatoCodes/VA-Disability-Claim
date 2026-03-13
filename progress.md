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
- Evidence quality scoring operational but all grades are F without local LLM (Ollama).
- Next bottleneck: Ollama with appropriate model for ContextValidator + EvidenceValidator.
