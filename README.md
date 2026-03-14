# VA Claims Privacy Engine

> **Local-first, air-gapped** disability claims analysis for Veterans.
> Identify potential VA disability claims from AWP, HAIMS, and JLV medical records — all PII redacted locally, nothing sent to external servers.

---

## Mission

Help Veterans identify potential VA disability claims from their medical records by mapping clinical text to VA Diagnostic Codes (DCs), evaluating evidence quality against the **Caluza Triangle** (Current Diagnosis + In-Service Event + Medical Nexus), and generating actionable reports — entirely offline.

---

## Architecture

```
PDFs (AWP / HAIMS / JLV)
        │
        ▼
┌─────────────────┐
│   Ingestion     │  PyMuPDF (digital) + DocTR (scanned OCR)
│   ingestion.py  │  → raw text, page numbers, record type
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│   Redaction     │  Presidio + custom military recognizers
│   redactor.py   │  → PII-free text, privacy score
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│  Claim Mapper   │  Fuzzy match to 600+ VA Diagnostic Codes
│  mapper.py      │  → raw claims with evidence snippets
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│Context Validator│  LLM (Ollama): ACTIVE / NEGATED / FAMILY_HISTORY /
│context_         │  QUESTIONNAIRE / UNCERTAIN / LAB_NEGATIVE
│validator.py     │  → filters false positives
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│Evidence Validator│  LLM (Ollama): Caluza Triangle scoring +
│evidence_         │  Chronicity (date span ≥ 6 months)
│validator.py      │  → evidence_score (0–100), evidence_grade (A–F)
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│  Report Gen     │  Plain-text + interactive HTML report
│  report.py      │  → evidence gaps, recommendations
└─────────────────┘
```

---

## Quick Start

### Prerequisites

| Requirement | Version | Notes |
|-------------|---------|-------|
| Python | **3.12** | 3.13+ incompatible with spacy/pydantic v1 |
| RAM | 16 GB minimum | 32 GB+ recommended for better hardware concurrency |
| [Ollama](https://ollama.com) | v0.17.7+ | Required for LLM-powered context + evidence scoring |

### 1. Clone and set up environment

```bash
git clone https://github.com/VatoCodes/VA-Disability-Claim.git
cd VA-Disability-Claim

python3.12 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Install Ollama and pull the model

```bash
# Install Ollama: https://ollama.com/download
ollama pull mistral-nemo:12b     # 7.1 GB — recommended (16 GB+ RAM)
# ollama pull mistral:7b         # 4.4 GB — fallback for 8 GB machines
```

### 3. Drop your PDFs

```
data/raw/ROMERO_DREW AWP.pdf
data/raw/ROMERO_DREW_JLV.pdf
data/raw/ROMERO_DREW HAIMS.pdf
```

### 4. Run the pipeline

**Single document:**
```bash
python -m src.main_orchestrator data/raw/my_record.pdf
```

**Single document with service dates (improves In-Service Event scoring):**
```bash
python -m src.main_orchestrator data/raw/my_record.pdf \
  --service-start 1998-06-01 \
  --service-end 2010-09-30
```

**Multi-document cross-file run (recommended — combines Caluza evidence across all records):**
```python
from src.main_orchestrator import run_multi_pipeline

run_multi_pipeline(
    ['data/raw/ROMERO_DREW AWP.pdf',
     'data/raw/ROMERO_DREW_JLV.pdf',
     'data/raw/ROMERO_DREW HAIMS.pdf'],
    service_start='1998-06-01',
    service_end='2010-09-30'
)
```

Reports are saved to `data/output/` (plain-text `.txt` + interactive `.html`).

### 5. Run tests

```bash
pytest tests/ -v   # 81 tests, 80 passing, 1 intentional baseline fail
```

---

## Project Structure

```
VA-Disability-Claim/
├── src/
│   ├── ingestion.py            # DocTR OCR + PyMuPDF extraction, record-type detection
│   ├── recognizers.py          # Custom military PII pattern recognizers
│   ├── redactor.py             # Presidio redaction wrapper
│   ├── validator.py            # Weighted privacy scoring
│   ├── mapper.py               # Fuzzy matching to 600+ VA Diagnostic Codes
│   ├── context_validator.py    # LLM context classification (false-positive filter)
│   ├── evidence_validator.py   # LLM Caluza Triangle + chronicity scoring
│   ├── report.py               # Plain-text + HTML report generator
│   ├── main_orchestrator.py    # CLI + run_pipeline() + run_multi_pipeline()
│   └── scraper/
│       ├── reddit_scraper.py       # r/VeteransBenefits research scraper
│       ├── deep_vbkb_scraper.py    # VBKB site-wide DC crawler
│       └── knowledge_processor.py  # Insight synthesis from scraped data
├── config/
│   ├── va_master_list.json     # 600+ VA Diagnostic Codes with keywords
│   └── test_truth.json         # Consolidated PII + Medical Ground Truth
├── data/
│   ├── research/               # Consensus research & synthesized insights
│   ├── raw/                    # Drop PDFs here (gitignored)
│   ├── processed/              # Redacted text (gitignored)
│   └── output/                 # Reports (gitignored)
├── tests/
│   ├── test_modules.py
│   ├── test_context_validator.py
│   ├── test_evidence_validator.py
│   ├── test_ingestion.py
│   ├── test_generate_keywords.py
│   ├── test_mapper_pages.py
│   └── test_nexus_search.py     # Nexus gap baseline (intentional fail)
├── requirements.txt
├── claud.md                   # Project constitution and data schema
└── README.md
```

---

## Caluza Triangle Scoring

Every claim is evaluated against the three VA service-connection requirements:

| Element | Weight | What the LLM looks for |
|---------|--------|------------------------|
| **Current Diagnosis** | 35% | ICD codes, "diagnosed with", assessment language |
| **In-Service Event** | 25% | Military bases, deployment, MOS/duty, service dates |
| **Medical Nexus** | 25% | "at least as likely as not", "due to service", causal opinions |
| **Chronicity** | 15% | Date span ≥ 6 months across records |

Evidence grades: **A** (≥85) · **B** (≥70) · **C** (≥55) · **D** (≥40) · **F** (<40)

---

## How Fuzzy Matching Works

Military records rarely use formal VA DC names. The mapper bridges the gap:

| What the Record Says | Mapped To |
|----------------------|-----------|
| "persistent ringing in ears" | **Tinnitus** (DC 6260) |
| "decreased ROM of lumbar spine" | **Lumbosacral Strain** (DC 5237) |
| "X-ray shows L4-L5 narrowing" | **Degenerative Arthritis** (DC 5242) |
| "prescribed Sumatriptan for head pain" | **Migraines** (DC 8100) |
| "uses CPAP, diagnosed OSA" | **Sleep Apnea** (DC 6847) |

---

## Privacy

| Layer | Protection |
|-------|------------|
| **OCR** | DocTR runs 100% locally |
| **Redaction** | Presidio + custom military recognizers (Name, SSN, Service Number, DOB, Location) |
| **Validation** | Weighted privacy score — 95% threshold before clinical analysis |
| **LLM** | Ollama runs locally; no data leaves the machine |
| **Git** | `.gitignore` blocks all raw data, processed files, and PII configs |

---

## Hardware Notes

| Machine | RAM | Recommended Model | max_workers |
|---------|-----|------------------|-------------|
| M1/M2 Pro | 16 GB | `mistral-nemo:12b` | 2 |
| M1/M2 Max | 32 GB | `mistral-nemo:12b` | 4–6 |
| NVIDIA RTX (24 GB+) | 32 GB+ | `mistral-nemo:12b` | 6–8 |
| Low-end / 8 GB | 8 GB | `mistral:7b` | 1–2 |

`max_workers` controls concurrent Ollama requests in `filter_claims()` / `score_claims()`. Ollama processes one inference at a time per model — set `max_workers` based on your inference speed so requests don't exceed the 120s HTTP timeout.

To override at call time:
```python
validator.filter_claims(claims, max_workers=6)
validator.score_claims(claims, full_text, max_workers=6)
```

---

## Baseline Results (2026-03-13, mistral-nemo:12b, 3-PDF multi-doc run)

| Metric | Value |
|--------|-------|
| Unique claims found | 103 |
| Cross-file (2+ documents) | 62 |
| Context-rejected | 27 |
| Valid scored | 76 |
| Top grade | D(53) — Lumbosacral Strain, Kidney Stones, Tinnitus |

All top-scoring claims have Current Diagnosis ✓ and In-Service Event ✓. Medical Nexus ("at least as likely as not") is the universal missing element — it lives in C&P exam reports and DBQ forms, not in encounter notes.

---

## Disclaimer

This tool is an automated analysis aid and is **NOT** a substitute for professional legal or medical advice. All processing happens locally — no data is transmitted to external servers.

## License

MIT
