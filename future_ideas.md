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

## 6. Precise Source Traceability & Evidence Aggregation
- **Problem**: 
  1. The final report simply tells the Veteran that a claim was found in "AWP" or "HAIMS" along with a single tiny text snippet. For a 150-page medical record, this makes it nearly impossible for the Veteran to go back to the original PDF and find the actual doctor's note to analyze it.
  2. Often, a condition is mentioned multiple times in the same document or across multiple documents. Returning just the "best" snippet hides the full scope of evidence from the Veteran.
- **Solution Options**:
  1. **Page Number Tracking & Complete Evidence Listing**: Update PyMuPDF/DocTR to map text blocks back to PDF page numbers. Instead of returning one snippet per claim, return a list of *all* high-confidence snippets across all documents, explicitly logging the source file and page number for each (e.g., `Snippet 1: ROMERO_DREW_AWP.pdf (Page 42)`, `Snippet 2: ROMERO_HAIMS.pdf (Page 5)`).
  2. **Section Header Parsing with Aggregation**: Implement regex to detect standard medical headers (Subjective, Objective, Assessment, Plan) above each snippet. The final report aggregates all evidence snippets by their medical section, so the Veteran can see if a condition was repeatedly logged in the "Assessment" sections versus just reported in "Family History".
  3. **Interactive Highlighted Output (Gold Standard)**: Generate an HTML report and a modified copy of the source PDFs with all evidence snippets highlighted in yellow. The report includes hyperlinks mapping every instance directly to the exact page and highlight in the PDF.

## 7. ~~Deep Knowledge Extraction (VBKB & Reddit)~~ ✅ DONE (2026-03-13)
- **Implemented** crawlers for site-wide knowledge extraction and a processor to synthesize community insights.

## 8. Automated Keyword Injection
- **Problem**: We have the "Top Growth Terms" from Reddit but they haven't been automatically injected into `va_master_list.json` yet.
- **Solution**: Update `knowledge_processor.py` to automatically suggest and (after user approval) append new keywords to the matching dictionary.
