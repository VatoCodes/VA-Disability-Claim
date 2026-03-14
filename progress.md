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

## Errors
- Python 3.14 incompatible with spacy/pydantic v1 — resolved by using Python 3.12 `.venv`.
- DocTR OCR on handwritten HAIMS forms produces garbled text on cursive sections — inherent limitation.
- Record type detection shows UNKNOWN on OCR'd docs — header keywords not in first 1000 chars of garbled text.

### 2026-03-13: Parallelized LLM Calls + Multi-Document Baseline

**Part 1 — Parallelization**
- Added `concurrent.futures.ThreadPoolExecutor` to `ContextValidator.filter_claims()` and `EvidenceValidator.score_claims()`.
- Default `max_workers=2` — Ollama processes 1 inference at a time on M1 Pro 16 GB with nemo:12b (~20-30s/call); 2 workers is the safe limit with 120s timeout (worst case: worker 2 waits 30s in queue + 30s inference = 60s < 120s).
- Increased HTTP timeout: 60s → 120s in both validators. The previous 60s caused mass fallback-to-heuristics when Ollama's queue backed up (→ all-F grades in first baseline attempt).
- Order of results preserved via index-mapped future dict.

**Part 2 — Multi-Document Baseline (2026-03-13, first cross-file Caluza run)**
- Ran `run_multi_pipeline()` across AWP + JLV + HAIMS with `service_start=1998-06-01`, `service_end=2010-09-30`.

  | Metric | Value |
  |--------|-------|
  | Unique claims found | 103 |
  | Cross-file claims (2+ docs) | 62 |
  | Rejected by ContextValidator | 27 |
  | Valid claims scored | 76 |
  | Strong evidence (A/B) | **0** |
  | D grades | 6 |
  | F grades | 70 |

- Top D-grade claims (highest scorers):

  | Claim | DC | Score | Diag | Service | Nexus |
  |-------|----|-------|------|---------|-------|
  | Lumbosacral Strain [CHRONIC] | 5237 | D(53) | ✓ 95% | ✓ 80% | ✗ |
  | Calculi of the Kidney | 7508 | D(53) | ✓ 95% | ✓ 80% | ✗ |
  | Traumatic Arthritis | 5010 | D(53) | ✓ 95% | ✓ 80% | ✗ |
  | Achalasia [CHRONIC] | 7204 | D(47) | ✓ 80% | ✓ 75% | ✗ |
  | Tinnitus [CHRONIC] | 6260 | D(47) | ✓ 85% | ✓ 70% | ✗ |

- **Universal pattern**: Current Diagnosis + In-Service Event found across the board; Medical Nexus always missing. Nexus ("at least as likely as not") is lexically absent from standard clinical records — it lives in C&P exam narratives and DBQ forms. A dedicated nexus search pass across wider text windows is the path to A/B grades.
- Privacy: 100% across all runs.

## Tests
- **82/82 passed, 0 failed** (was 80/80; 2 previously skipped tests now collected)
- New tests added this session:
  - `test_lab_negative_is_rejected` — LAB_NEGATIVE category rejected by filter_claims
  - `test_service_dates_injected_into_prompt` — service dates appear in LLM prompt
  - `TestClaimLevelChronicity` (6 tests) — `_extract_claim_window`, scoped date exclusion/inclusion, `score_claims` integration
- EvidenceValidator: 35 tests total
- ContextValidator: 3 tests total

## Results
- Full pipeline operational end-to-end on real scanned and digital PDFs.
- Ollama active with `mistral-nemo:12b`; eliminating 44+ false positives across 3 PDFs (vs 13 with 7b).
- First multi-document baseline complete: 103 claims found, 62 cross-file, 76 valid, top score D(53).
- Medical Nexus is the universal bottleneck — all D grades have Diagnosis + Service but no Nexus.
- Parallelization in place (max_workers=2, timeout=120s) — correct results, no heuristic fallbacks.
- Next: dedicated nexus search pass (wider window, C&P-specific keywords) to lift top claims to A/B.
