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

| Issue | Impact | Root Cause |
|-------|--------|------------|
| Chronicity is document-level, not claim-level | Every claim in a multi-year doc scores full chronicity — regardless of whether that specific condition appears once or 50 times | `_extract_dates()` scans full text; `_evaluate_chronicity()` uses global min/max |
| No service date context | In-Service Event always scores 0 unless "active duty"/"Fort X" appears in the snippet | Pipeline has no knowledge of Veteran's service period |
| Evidence snippet too narrow | Lab result negations ("result: negative") fall outside the snippet window | Snippet window not configurable; too small for multi-line lab entries |
| No LAB_NEGATIVE pattern | ContextValidator prompt only catches linguistic negations, not structured lab result negatives | SYSTEM_PROMPT missing explicit lab result category |
| Single-document isolation | Claims from AWP, JLV, and HAIMS scored independently — no cross-file evidence aggregation | Each `run_pipeline()` call is stateless |

## Constraints
- **LLM Dependency**: Without Ollama running, ContextValidator and EvidenceValidator fall back to heuristics, producing high false-positive rates and all-F grades.
- **OCR Handwriting**: DocTR handles printed text well but garbles handwritten cursive on military intake forms (HAIMS).
- **Caluza Triangle Single-Doc Limitation**: In-Service Event and Medical Nexus scores will always be 0 on clinical records alone. Multi-document runs and/or service date injection are required to score these elements.
