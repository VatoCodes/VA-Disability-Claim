# Future Ideas & Backlog

These are feature ideas, optimizations, and technical debt items to consider for future development sessions on the VA Claims Pipeline:

## 1. LLM-Powered Keyword Generation
- **Problem**: Our `scraping-vbkb` tool successfully downloaded 600+ Diagnostic Codes and their formal condition names. However, our `ClaimMapper` uses fuzzy matching to detect these conditions in unstructured medical text. The formal condition name (e.g. "Major Depressive Disorder") is rarely what a doctor types into a chart (e.g. "low mood", "sadness", "crying spells").
- **Solution**: We should write a script that iterates through the `va_master_list.json` and uses a lightweight local LLM (or API) to automatically generate 5-10 common "layman terms" and "medical abbreviations" for all 600+ newly scraped conditions. This will drastically improve the fuzzy matcher's detection accuracy.

## 2. JSL Healthcare NLP Container Integration
- **Problem**: We currently use Microsoft Presidio for baseline PII redaction. While decent for general names and SSNs, it lacks the context-awareness to accurately scrub complex medical datasets without leaking tricky PHI (like specific localized clinic names) or accidentally scrubbing valid medical conditions that sound like names (e.g., "Parkinson's").
- **Solution**: Integrate the John Snow Labs (JSL) Healthcare NLP Docker container. We need to implement the fallback execution path in `main_orchestrator.py` so that if Presidio scores below 95% on the `MilitaryRedactionValidator`, the pipeline routes the text to the JSL container for enterprise-grade scrubbing.

## 3. Autoresearch Optimization Loop (Karpathy Framework) [/] IN PROGRESS (2026-03-13)
- **Problem**: We are manually tweaking `fuzzy_threshold` parameters and system prompts for the Context and Evidence validators. Finding the most accurate configuration is slow and relies on guessing.
- **Solution**: Implement an autonomous, self-improving loop inspired by Karpathy's "Autoresearch".
  1. Create `config.yaml` to hold our target variables (fuzzy thresholds, system prompts).
  2. The agent reads the current config, makes an isolated modification based on a hypothesis, and triggers a pipeline run against `test_truth.json`.
  3. Objective metric is generated (e.g., 98/100 privacy score, 92/100 correct diagnosis matches).
  4. The loop runs overnight, automatically saving configurations that improve the score and discarding those that lower it.
- **Status**: Established `config/test_truth.json` with medical ground truth and refined the evaluation loop logic. Baseline established.

## 4. OCR Confidence Thresholding for Scanned PDFs
- **Problem**: DocTR fallback on scanned documents is highly accurate, but it doesn't gracefully handle entirely blank pages or exceptionally blurry artifacts, wasting CPU cycles.
- **Solution**: Implement an image pre-processing step (via OpenCV) before DocTR extraction to threshold the image and detect if it is "mostly blank" to entirely skip processing that page.

## 4. ~~Advanced Chronicity Rules~~ ✅ DONE (2026-03-13)
- **Implemented** in `src/evidence_validator.py` — regex date extraction across 5 date formats, 6-month span threshold, integrated as part of the EvidenceValidator composite score.

## 5. ~~Contextual Claim Validation (False Positive Reduction)~~ ✅ DONE (2026-03-13)
- **Implemented** in `src/context_validator.py` — LLM-powered context classification (ACTIVE_DIAGNOSIS, NEGATED, FAMILY_HISTORY, QUESTIONNAIRE). Integrated as Step 4.5 in the pipeline.

## 6. ~~Precise Source Traceability & Evidence Aggregation~~ ✅ PARTIALLY DONE (2026-03-13)
- **Implemented**: Page number tracking (`page_numbers` field on claims), `[PAGE X]` marker injection in ingestion, interactive HTML report with keyword highlighting and grade filters.
- **Remaining**: Section header parsing (SOAP notes) and PDF highlight linking are still open for a future iteration.

## 7. ~~Deep Knowledge Extraction (VBKB & Reddit)~~ ✅ DONE (2026-03-13)
- **Implemented** crawlers for site-wide knowledge extraction and a processor to synthesize community insights.
- **Recent**: Added article content extraction and standard output paths.

## 9. Tiered Model Support (Hardware-Aware Defaults)
- **Problem**: The pipeline now defaults to `mistral-nemo:12b`. Veterans on 8 GB machines need to manually switch back to `mistral:7b`.
- **Solution**: Add a `--model` CLI flag with auto-detection logic: check available RAM at startup and suggest the appropriate tier (8 GB → mistral:7b, 16 GB → mistral-nemo:12b, 32 GB+ → llama3.1:8b or similar). Document the tiers in README.

## ~~10. Service Period Context Injection~~ ✅ DONE (2026-03-13)
- **Implemented** in `src/context_validator.py` and `src/evidence_validator.py` — `service_start`/`service_end` params injected into LLM prompts. Exposed as `--service-start` / `--service-end` CLI flags in `main_orchestrator.py`.

## 12. Dedicated Nexus Search Pass [PRIORITY]
- **Problem**: Medical Nexus is missing from all scored claims. The 300-char snippet window around matched keywords only captures encounter note text — "at least as likely as not" nexus language appears in C&P exam narratives and DBQ forms, not in the same paragraph as the condition keyword.
- **Baseline**: `tests/test_nexus_search.py` confirms that 500-char windows miss distant nexus evidence.
- **Solution**: After the initial `ClaimMapper` pass, run a second targeted search across the full document text for known nexus phrases ("at least as likely as not", "due to service", "secondary to", "nexus", "service-connected"). Associate any nexus hits with the nearest condition keyword and inject the nexus snippet into that claim's `evidence_snippet` before `EvidenceValidator` runs. This should lift the top D-grade claims (Lumbosacral Strain, Tinnitus, Kidney Stones) to B or A.

## ~~11. Multi-Document Aggregated Pipeline Run~~ ✅ DONE (2026-03-13)
- **Implemented** as `run_multi_pipeline(pdf_paths, ...)` in `src/main_orchestrator.py`. Extracts and redacts each PDF, builds combined `{filename: text}` records dict, passes to `ClaimMapper.find_potential_claims()` for cross-file claim merging by DC code. Cross-file `is_chronic=True` assigned for conditions found in 2+ documents. Evidence scored against combined text.

## 8. Automated Keyword Injection
- **Problem**: We have the "Top Growth Terms" from Reddit but they haven't been automatically injected into `va_master_list.json` yet.
- **Solution**: Update `knowledge_processor.py` to automatically suggest and (after user approval) append new keywords to the matching dictionary.
