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

### 2026-03-13: mistral-nemo:12b Upgrade + Logic Improvements

**Part 1 — Model upgrade to mistral-nemo:12b**
- Updated default model in `src/context_validator.py` and `src/evidence_validator.py` from `mistral:7b` → `mistral-nemo:12b`.
- Re-ran full baseline on all 3 PDFs with nemo active:

  | PDF | Found | Valid | Rejected | Δ vs 7b |
  |-----|-------|-------|----------|---------|
  | AWP (144p digital) | ~72 | **55** | ~17 | −12 valid (17% more filtered) |
  | JLV (578p digital) | 44 | **40** | 4 | −4 valid (9% more filtered) |
  | HAIMS (48p scanned) | 70 | **47** | 23 | −15 valid (33% more filtered) |

- The 12b model is significantly more conservative: eliminated an additional ~31 false positives vs 7b across all three files. HAIMS rejection rate went from 11% → 33% (dominated by OCR'd intake form templates).

**Part 2 — Five logic improvements**

1. **Claim-level chronicity** — `_extract_claim_window(text, keyword, window=500)` added to `EvidenceValidator`. Each claim now extracts dates from ±500 chars around its matched keyword, not the full document. Prevents global date ranges from inflating chronicity for single-mention conditions.

2. **Service date CLI flags** — Added `--service-start` and `--service-end` to `main_orchestrator.py` CLI and `run_pipeline()`. Both `ContextValidator` and `EvidenceValidator` accept `service_start`/`service_end` params and inject them into the LLM user prompt so the model can detect in-service events by date range.

3. **Expanded evidence snippet window** — `ClaimMapper._extract_snippet` `context_chars` default raised from 80 → 300. Lab result negations that previously fell outside the snippet window now appear in context.

4. **LAB_NEGATIVE category** — Added as 6th category to `ContextValidator.SYSTEM_PROMPT`. `filter_claims()` now rejects `LAB_NEGATIVE` alongside NEGATED/FAMILY_HISTORY/QUESTIONNAIRE. Directly addresses the Cervicitis false-positive from JLV p.252.

5. **Multi-document pipeline** — `run_multi_pipeline(pdf_paths, ...)` added to `main_orchestrator.py`. Accepts a list of PDFs, extracts + redacts each, builds a combined `{filename: text}` records dict, runs a single merged `ClaimMapper.find_potential_claims()` call (already cross-file aware), then runs LLM validation and evidence scoring on the combined text. Cross-file `is_chronic=True` assigned when same DC code appears in 2+ documents.

### 2026-03-13: Truth Consolidation & Nexus Baseline Verification
- Consolidated `config/test_truth.json` to include medical ground truth (Diagnostic Codes, conditions, and evidence markers) alongside PII.
- Standardized all scraper output paths (Reddit, VBKB, Processor) to project root `data/research/`.
- Refreshed local knowledge base with deep VBKB scrapes (article content) and targeted Reddit post bodies.
- Created `tests/test_nexus_search.py` to establish a baseline for finding disconnected evidence.
- **Verified Nexus Gap**: Baseline run confirmed that current 500-char window misses nexus evidence when separated from initial keywords (Intentional test failure).

## Errors
- Python 3.14 incompatible with spacy/pydantic v1 — resolved by using Python 3.12 `.venv`.
- DocTR OCR on handwritten HAIMS forms produces garbled text on cursive sections — inherent limitation.
- Record type detection shows UNKNOWN on OCR'd docs — header keywords not in first 1000 chars of garbled text.
- **Nexus Search Failure**: Identified that 800-char snippet windows are insufficient for multi-page medical records where Nexus language is distant from symptoms.

## Tests
- **80/81 passed, 1 failed** (Intentional failure on `test_nexus_search_baseline` to validate optimization need).
- Total tests: 81 (Added `test_nexus_search_baseline`).

## Results
- Full pipeline operational end-to-end on real scanned and digital PDFs.
- Ollama active with `mistral-nemo:12b`; eliminating 44+ false positives across 3 PDFs.
- Medical Nexus is the universal bottleneck — all D grades have Diagnosis + Service but no Nexus.
- **Next**: Implement secondary Nexus search pass to lift top claims to A/B grades using newly synthesized research data.
