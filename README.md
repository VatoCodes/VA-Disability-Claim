# VA Claims Privacy Engine 🛡️

> **Local-first, air-gapped** disability claims guide for Veterans.  
> Compare private medical records against the VA Master List while masking all PII.

---

## 🎯 Mission

Help Veterans identify potential VA disability claims from their **AWP**, **HAIMS**, and **JLV** medical records — without any data ever leaving their machine.

## 🏗️ Architecture

```
┌──────────────┐     ┌──────────────┐     ┌──────────────┐
│  Scanned PDF │────▸│  DocTR       │────▸│  Raw Text    │
│  (AWP/HAIMS/ │     │  Extraction  │     │              │
│   JLV)       │     └──────────────┘     └──────┬───────┘
└──────────────┘                                 │
                                                 ▼
                                    ┌────────────────────┐
                                    │  Redaction Wrapper  │
                                    │  (Presidio / JSL)   │
                                    └─────────┬──────────┘
                                              │
                              ┌───────────────┼───────────────┐
                              ▼               ▼               ▼
                    ┌──────────────┐ ┌──────────────┐ ┌──────────────┐
                    │  Validator   │ │  Claim Mapper │ │  Report Gen  │
                    │  (Privacy    │ │  (Fuzzy Match │ │  (Potential   │
                    │   Score)     │ │   to VA DCs)  │ │   Claims)    │
                    └──────────────┘ └──────────────┘ └──────────────┘
```

## 📁 Project Structure

```
/VA-Claims-Privacy-Engine
├── src/
│   ├── recognizers.py         # Custom military PII pattern recognizers
│   ├── ingestion.py           # DocTR extraction + record-type detection
│   ├── redactor.py            # Modular Presidio/JSL redaction wrapper
│   ├── validator.py           # Weighted privacy scoring & validation
│   ├── mapper.py              # Fuzzy matching to VA Diagnostic Codes
│   ├── report.py              # Veteran Claim Report generator
│   └── main_orchestrator.py   # Full pipeline CLI
├── config/
│   ├── va_master_list.json    # Symptom-to-DC boilerplate (30 codes)
│   └── test_truth.json        # Sample PII for validation (fake data)
├── data/
│   ├── raw/                   # Drop your PDFs here (gitignored)
│   ├── processed/             # Redacted text output (gitignored)
│   └── output/                # Final reports (gitignored)
├── tests/
│   └── test_modules.py        # Unit tests
├── requirements.txt
├── .gitignore
└── README.md
```

## 🔒 Privacy Shield

| Layer | Protection |
|-------|-----------|
| **OCR** | DocTR (Mindee) runs 100% locally — no API calls |
| **Redaction** | Presidio + custom military recognizers mask Name, SSN, Service Number, DOB, Location |
| **Validation** | Weighted privacy score (95% threshold) catches leaks before clinical analysis |
| **JSL Upgrade** | If score < 95%, system suggests John Snow Labs container for 15-50% better clinical accuracy |
| **Git** | `.gitignore` blocks all raw data, processed files, and PII configs |

## 🚀 Quick Start

### Prerequisites

- **Python 3.10+**
- **16GB RAM** minimum (GPU recommended for HAIMS scans)

### Installation

```bash
git clone https://github.com/your-username/VA-Claims-Privacy-Engine.git
cd VA-Claims-Privacy-Engine
pip install -r requirements.txt
```

### Usage

```bash
# Basic usage
python -m src.main_orchestrator data/raw/my_scan.pdf

# With ground-truth validation
python -m src.main_orchestrator data/raw/my_scan.pdf --truth config/test_truth.json

# With custom threshold
python -m src.main_orchestrator data/raw/my_scan.pdf --threshold 80

# Using JSL engine (requires container)
python -m src.main_orchestrator data/raw/my_scan.pdf --engine jsl
```

### Run Tests

```bash
python -m pytest tests/ -v
```

## 📋 Record Types

| Type | Description | Specific Handling |
|------|-------------|-------------------|
| **AWP** (AHLTA Web Print) | Base electronic record with lab results & encounter notes | Clean digital text extraction |
| **HAIMS** | Global repository for radiographs, clinical photos, scanned paper | Noise-tolerant, layout-aware DocTR inference; dense scan resilient |
| **JLV** (Joint Longitudinal Viewer) | Longitudinal view across DoD & VA systems (VistA, Cerner) | Tabular data extraction; chronicity detection |

## 🔍 How Fuzzy Matching Works

Military records rarely use formal VA Diagnostic Code names. The system bridges this gap:

| What the Record Says | What the System Maps It To |
|----------------------|---------------------------|
| "persistent ringing in ears" | **Tinnitus** (DC 6260) |
| "decreased ROM of lumbar spine" | **Lumbosacral Strain** (DC 5237) |
| "X-ray shows L4-L5 narrowing" | **Degenerative Arthritis** (DC 5242) |
| "prescribed Sumatriptan for head pain" | **Migraines** (DC 8100) |
| "uses CPAP, diagnosed OSA" | **Sleep Apnea** (DC 6847) |

## ⚙️ Hardware Requirements

| Setup | RAM | GPU | Use Case |
|-------|-----|-----|----------|
| **Minimum** | 16GB | None | AWP/JLV text extraction |
| **Recommended** | 32GB | NVIDIA RTX | HAIMS scans (15-50% faster) |
| **JSL Tier** | 32GB+ | A10/A100 | High-accuracy clinical reasoning |

## ⚠️ Disclaimer

This tool is an **automated analysis aid** and is NOT a substitute for professional legal or medical advice. All processing happens locally — no data is transmitted to external servers.

## 📄 License

MIT
