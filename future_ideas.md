# Future Ideas & Backlog

These are feature ideas, optimizations, and technical debt items to consider for future development sessions on the VA Claims Pipeline:

## 1. LLM-Powered Keyword Generation
- **Problem**: Our `scraping-vbkb` tool successfully downloaded 600+ Diagnostic Codes and their formal condition names. However, our `ClaimMapper` uses fuzzy matching to detect these conditions in unstructured medical text. The formal condition name (e.g. "Major Depressive Disorder") is rarely what a doctor types into a chart (e.g. "low mood", "sadness", "crying spells").
- **Solution**: We should write a script that iterates through the `va_master_list.json` and uses a lightweight local LLM (or API) to automatically generate 5-10 common "layman terms" and "medical abbreviations" for all 600+ newly scraped conditions. This will drastically improve the fuzzy matcher's detection accuracy.

## 2. JSL Healthcare NLP Container Integration
- **Problem**: We currently use Microsoft Presidio for baseline PII redaction. While decent for general names and SSNs, it lacks the context-awareness to accurately scrub complex medical datasets without leaking tricky PHI (like specific localized clinic names) or accidentally scrubbing valid medical conditions that sound like names (e.g., "Parkinson's").
- **Solution**: Integrate the John Snow Labs (JSL) Healthcare NLP Docker container. We need to implement the fallback execution path in `main_orchestrator.py` so that if Presidio scores below 95% on the `MilitaryRedactionValidator`, the pipeline routes the text to the JSL container for enterprise-grade scrubbing.

## 3. OCR Confidence Thresholding for Scanned PDFs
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

## 9. Tiered Model Support (Hardware-Aware Defaults)
- **Problem**: The pipeline currently hardcodes `mistral:7b` as the default model. Veterans on 8 GB machines can run this fine, but 16 GB+ users could get significantly better medical reasoning from `mistral-nemo:12b` without any manual config.
- **Solution**: Add a `--model` CLI flag with auto-detection logic: check available RAM at startup and suggest the appropriate tier (8 GB → mistral:7b, 16 GB → mistral-nemo:12b, 32 GB+ → llama3.1:8b or similar). Document the tiers in README.

## 10. Service Period Context Injection
- **Problem**: The pipeline has no knowledge of the Veteran's service dates, so In-Service Event always scores 0 unless military keywords appear in the same snippet as the condition.
- **Solution**: Add `--service-start` and `--service-end` CLI flags. Inject these into both the ContextValidator and EvidenceValidator LLM prompts so the model can reason: "this 2013 acne note falls within the 2011–2015 service window → IS an in-service event."

## 11. Multi-Document Aggregated Pipeline Run
- **Problem**: Each `run_pipeline()` call is stateless. A diagnosis in JLV, an in-service event in AWP, and a nexus in a C&P exam are scored as three isolated, incomplete claims instead of one strong composite claim.
- **Solution**: Build a `run_multi_pipeline()` entry point that accepts a list of PDFs, merges claims by DC code across files, and produces a unified Caluza score. The `found_in` and `is_chronic` fields in the schema are already designed for this.

## 8. Automated Keyword Injection
- **Problem**: We have the "Top Growth Terms" from Reddit but they haven't been automatically injected into `va_master_list.json` yet.
- **Solution**: Update `knowledge_processor.py` to automatically suggest and (after user approval) append new keywords to the matching dictionary.
