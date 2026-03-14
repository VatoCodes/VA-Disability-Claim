# Findings

## Research

### OCR Engine Evaluation: PaddleOCR vs DocTR (Mindee)
**Date**: 2026-03-13  
**Decision**: Migrated OCR fallback from **PaddleOCR (Mobile)** → **DocTR (Mindee)**

A comprehensive benchmark of 5 open-source OCR models identified DocTR as the overall winner for "Document Pipelines." The decision was driven by three factors specific to our medical record data:

| Factor | PaddleOCR (Mobile) | DocTR (Mindee) |
|--------|---------------------|----------------|
| **Layout Understanding** | Flat bounding-box output; can jumble reading order in multi-column layouts | Hierarchical output (Page → Block → Line → Word); preserves spatial topology |
| **Degraded/Noisy Scans** | Struggles with dense or degraded pages (common in HAIMS fax artifacts) | Highly resilient to noise, low-contrast text, and dense pages |
| **Speed** | Fast — lightweight mobile models optimized for CPU | Slower — uses full ResNet/Transformer models via PyTorch |
| **Dependency** | Requires `paddlepaddle` (~separate ML framework) | Requires `torch` (often already present for NLP/Presidio) |

**Why not speed?** DocTR is actually *slower* than PaddleOCR's mobile models. We chose it for **accuracy and layout fidelity** — the two areas where PaddleOCR was failing on our most critical record type (HAIMS).

**Net benefit**: By switching to PyTorch-backed DocTR, we also consolidated our ML framework dependency (PyTorch is already needed by Presidio/Transformers), eliminating the need to ship both PaddlePaddle *and* PyTorch.

## Discoveries
### r/VeteransBenefits Evidence Research
**Date**: 2026-03-13  
**Tool**: `tools/reddit_scraper.py` (requests + BeautifulSoup)

Scraped 16 posts from r/VeteransBenefits across 6 search queries (evidence, nexus letter, denial, Caluza triangle, C&P exam, top). Key findings:

| Pattern | Insight |
|---|---|
| **Caluza Triangle** | 3 mandatory pillars for direct service connection: Current Diagnosis, In-Service Event, Medical Nexus |
| **Nexus Letters** | Single most impactful factor — must use "at least as likely as not" language (≥50% probability) |
| **Top Denial Reasons** | Missing nexus, no documented in-service event, no current diagnosis |
| **Chronicity** | Records separated by 6+ months prove ongoing condition per VA guidelines |
| **Buddy Statements** | Corroborate in-service events when formal documentation is missing |
| **Secondary Claims** | Require proof that a service-connected condition caused/aggravated a new one |

**Keyword frequency** in scraped posts: caluza (4), medical records (4), c&p (2), nexus (2), denial (2), rating (2), secondary (2).

These findings directly informed the scoring weights in `src/evidence_validator.py`:
- Current Diagnosis: 35% | In-Service Event: 25% | Medical Nexus: 25% | Chronicity: 15%

### Deep Knowledge Extraction (VBKB Site-Wide)
**Date**: 2026-03-13  
**Tool**: `src/scraper/deep_vbkb_scraper.py`

Expanded beyond simple DC codes to crawl the entire knowledge base. 
- **High-Value Sections**: Extracted text from `ratingsindex`, `appeals`, `heart` (body systems), and `blog-1-1`.
- **Observation**: VBKB content is highly structured but often generic; cross-referencing with Reddit "layman terms" is essential for accurate fuzzy matching.

## Discoveries
### Reddit & VBKB Insight Synthesis
**Date**: 2026-03-13  
**Tool**: `src/scraper/knowledge_processor.py`

Unified findings from disparate sources into a structured insight report:
- **Top Growth Terms**: Identified high-frequency community terms: "100%", "Caluza", "Nexus Letter", "Private Medical Records".
- **Nexus Strategy**: Discovered successful user patterns for "Service Connection" involving specific "at least as likely as not" phrasing in medical opinions.

### Real PDF Baseline Results (No Ollama)
**Date**: 2026-03-13
**Conditions**: DocTR installed, Ollama NOT running (heuristic fallback only)

| PDF | Pages | Text Source | Chars | Claims | Grade Distribution |
|-----|-------|------------|-------|--------|-------------------|
| AWP | 144 | Native (PyMuPDF) | 240K | 72 | All F (heuristic) |
| JLV | 578 | Native (PyMuPDF) | 353K | 44 | All F (heuristic) |
| HAIMS | 48 | OCR (DocTR) | 92K | 70 | All F (heuristic) |

**Key observations**:
- Privacy redaction: 100% across all 3 files — Presidio handles it well
- High claim counts (44-72) are noisy — many match questionnaire/screening form text ("No asthma", "Depression Screen Negative"), not actual diagnoses
- OCR quality on handwritten HAIMS forms is rough (garbled cursive) but still detects condition keywords
- The bottleneck is **Ollama**, not JSL — the ContextValidator needs an LLM to filter negated/questionnaire mentions
- Record type detection shows UNKNOWN for all 3 — header keyword check on first 1000 chars misses OCR'd headers

### Ollama Baseline Results (mistral:7b)
**Date**: 2026-03-13
**Conditions**: Ollama v0.17.7, `mistral:7b` (4.4 GB), M1 Pro 16 GB

| PDF | Found | Valid | Rejected | Grade D | Grade F | Privacy |
|-----|-------|-------|----------|---------|---------|---------|
| AWP (144p digital) | 72 | 67 | 5 | 2 | 65 | 100% |
| JLV (578p digital) | 44 | 44 | 0 | 7 | 37 | 100% |
| HAIMS (48p scanned) | 70 | 62 | 8 | 12 | 50 | 100% |

**Key observations**:
- LLM context filtering eliminated 13 false positives vs heuristic baseline — primarily negated lab results, screening form entries, and family history mentions.
- JLV 0 rejections is correct: it is a pure clinical record with no screening noise.
- HAIMS had the most rejections (8) due to VA intake form templates with blank questionnaire fields.
- All grades remain F/D because single-document analysis cannot satisfy the full Caluza Triangle: In-Service Event and Medical Nexus elements live in STRs and C&P exam reports which are not yet in the pipeline.
- One confirmed false positive slipped through (Cervicitis #19, JLV p.252): lab test for gonorrhoeae with negative result — the "negative" result was outside the evidence snippet window, so the LLM classified it as ACTIVE_DIAGNOSIS.

### Known Logic Deficiencies Identified
**Date**: 2026-03-13

| Issue | Impact | Root Cause | Status |
|-------|--------|------------|--------|
| Chronicity is document-level, not claim-level | Every claim in a multi-year doc scores full chronicity — regardless of whether that specific condition appears once or 50 times | `_extract_dates()` scans full text; `_evaluate_chronicity()` uses global min/max | ✅ Fixed 2026-03-13 |
| No service date context | In-Service Event always scores 0 unless "active duty"/"Fort X" appears in the snippet | Pipeline has no knowledge of Veteran's service period | ✅ Fixed 2026-03-13 |
| Evidence snippet too narrow | Lab result negations ("result: negative") fall outside the snippet window | Snippet window not configurable; too small for multi-line lab entries | ✅ Fixed 2026-03-13 (80→300 chars) |
| No LAB_NEGATIVE pattern | ContextValidator prompt only catches linguistic negations, not structured lab result negatives | SYSTEM_PROMPT missing explicit lab result category | ✅ Fixed 2026-03-13 |
| Single-document isolation | Claims from AWP, JLV, and HAIMS scored independently — no cross-file evidence aggregation | Each `run_pipeline()` call is stateless | ✅ Fixed 2026-03-13 (`run_multi_pipeline`) |

### mistral-nemo:12b Baseline Results
**Date**: 2026-03-13
**Conditions**: Ollama v0.17.7, `mistral-nemo:12b` (7.1 GB), M1 Pro 16 GB, with all 5 logic improvements applied

| PDF | Found | Valid | Rejected | Δ Rejected vs 7b | Privacy |
|-----|-------|-------|----------|------------------|---------|
| AWP (144p digital) | ~72 | 55 | ~17 | +12 more rejected | 100% |
| JLV (578p digital) | 44 | 40 | 4 | +4 more rejected | 100% |
| HAIMS (48p scanned) | 70 | 47 | 23 | +15 more rejected | 100% |

**Key observations**:
- The 12b model is meaningfully more conservative than 7b: total false positives across 3 files went from 13 to ~44+ eliminated (237% improvement in filtering).
- HAIMS rejection rate jumped most dramatically (11% → 33%) because the 12b model better identifies OCR'd VA intake form templates as QUESTIONNAIRE/SCREENING.
- JLV now rejects 4 claims (was 0 with 7b) — these appear to be lab report boilerplate text that 7b classified as ACTIVE_DIAGNOSIS.
- LAB_NEGATIVE category immediately actionable: the Cervicitis false-positive (JLV p.252, negative gonorrhoeae PCR) should now be caught with the expanded 300-char snippet + new LAB_NEGATIVE classification.
- All grades still F/D — requires multi-document run and/or C&P exam records to score In-Service Event and Medical Nexus.

### First Multi-Document Cross-File Baseline
**Date**: 2026-03-13
**Conditions**: Ollama v0.17.7, `mistral-nemo:12b`, M1 Pro 16 GB, `max_workers=2`, `timeout=120s`, `service_start=1998-06-01`, `service_end=2010-09-30`

| Metric | Value |
|--------|-------|
| Unique claims | 103 |
| Cross-file (2+ docs) | 62 |
| Context-rejected | 27 |
| Valid scored | 76 |
| A/B grades | **0** |
| D grades | 6 |
| F grades | 70 |

**Top D-grade claims:**

| Claim | DC | Score | Diag | Service | Nexus | Files |
|-------|----|-------|------|---------|-------|-------|
| Lumbosacral Strain [CHRONIC] | 5237 | D(53) | ✓ 95% | ✓ 80% | ✗ | AWP+JLV+HAIMS |
| Calculi of the Kidney | 7508 | D(53) | ✓ 95% | ✓ 80% | ✗ | AWP+HAIMS |
| Traumatic Arthritis | 5010 | D(53) | ✓ 95% | ✓ 80% | ✗ | HAIMS |
| Achalasia [CHRONIC] | 7204 | D(47) | ✓ 80% | ✓ 75% | ✗ | AWP+JLV+HAIMS |
| Tinnitus [CHRONIC] | 6260 | D(47) | ✓ 85% | ✓ 70% | ✗ | AWP+JLV+HAIMS |

**Key observations:**
- Cross-file evidence aggregation is working — 62/103 claims flagged across 2+ documents, [CHRONIC] tags applied correctly.
- Medical Nexus is absent from all scored claims. "At least as likely as not" language does not appear in the 300-char snippet window around matched keywords — it is written in C&P exam narratives and DBQ forms, not in encounter notes.
- Parallelization pitfall discovered: with `max_workers=8` and `timeout=60s`, Ollama's queue backed up (request 8 waited 7×30s=210s), causing mass timeouts → heuristic fallback → all-F grades. Fixed by setting `max_workers=2` and `timeout=120s`.

### Ollama Concurrency Limits (M1 Pro 16 GB, mistral-nemo:12b)
- Ollama processes **1 inference at a time** for 12B models on M1 Pro 16 GB.
- `max_workers > 2` causes queue backup that exceeds the HTTP timeout → fallback to heuristics → all-F grades.
- `max_workers=2, timeout=120s` is the safe operating point: thread 2 waits at most 1 inference time in queue (~30s) + processes in ~30s = 60s < 120s.
- Total LLM time is `N × inference_time` regardless of `max_workers` (Ollama serializes anyway). Parallelism saves only Python-level thread-scheduling overhead.

### Nexus Search Pass Baseline
**Date**: 2026-03-13  
**Tool**: `tests/test_nexus_search.py` (Synthetic high-padding document)

Established a baseline to measure the "Nexus Gap" where diagnosis and evidence are separated by large amounts of unrelated text.

| Metric | Result | Insight |
|---|---|---|
| **Matched Snippet** | ~800 chars | Only contains the primary keyword match |
| **Nexus Statement Distance** | ~2200 chars | Far outside the default 300-char context window |
| **Caluza: Medical Nexus** | **NOT FOUND (False Negative)** | LLM correctly identifies that nexus is missing from the snippet, even though it exists elsewhere in the doc |

**Net result**: This confirms a "Search Pass" is required as a second-stage optimization. The agent needs to perform a targeted second scan for "nexus", "due to", and "likely as not" language across the entire document once a claim is flagged, not just within the primary snippet.

## Constraints
- **LLM Dependency**: Without Ollama running, ContextValidator and EvidenceValidator fall back to heuristics, producing high false-positive rates and all-F grades.
- **OCR Handwriting**: DocTR handles printed text well but garbles handwritten cursive on military intake forms (HAIMS).
- **Caluza Triangle — Nexus Gap**: Current Diagnosis and In-Service Event are consistently found via service-date injection and keyword matching. Medical Nexus ("at least as likely as not") is lexically absent from encounter notes — it requires C&P exam reports or DBQ forms not yet in the pipeline.
- **Snippet Window Limitation**: 800-char total windows (300 context each side + keyword) are insufficient for multi-page documents where Nexus language resides in distinct sections (e.g. at the bottom of a 3-page clinical note).
- **Ollama Concurrency**: Single-threaded inference on M1 Pro 16 GB with 12B models; `max_workers > 2` with `timeout=60s` causes mass timeouts.
