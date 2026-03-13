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

## Constraints
- **LLM Dependency**: Without Ollama running, ContextValidator and EvidenceValidator fall back to heuristics, producing high false-positive rates and all-F grades.
- **OCR Handwriting**: DocTR handles printed text well but garbles handwritten cursive on military intake forms (HAIMS).
