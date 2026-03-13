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

## Constraints
(To be updated after Discovery)
