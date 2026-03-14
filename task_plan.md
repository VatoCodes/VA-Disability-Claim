# Task Plan
## Phases
- [x] Phase 1: B - Blueprint (Data schema, architecture)
- [x] Phase 2: L - Link (Dependencies, recognizers, ingestion)
- [x] Phase 3: A - Architect (Redactor, validator, mapper, orchestrator)
- [x] Phase 4: S - Stylize (Report generator, README)
- [x] Phase 5: T - Trigger (Tests, validation)
- [ ] Phase 6: O - Optimize (Autoresearch Framework)

## Goals
- [x] Complete Discovery
- [x] Define Data Schema
- [x] Define Architecture SOPs
- [x] Implement and Test Tools

## Checklists
- [x] Answer 5 Discovery Questions
- [x] Define Payload Shape
- [x] Unit tests passing (80/80)

## Next Steps
- [x] Deploy with Python 3.12 for full Presidio/spacy compatibility (.venv312)
- [x] Install DocTR and test with real scanned PDFs
- [ ] Implement JSL container integration
- [x] Add chronicity detection across multi-year records
- [x] Add Caluza Triangle evidence quality scoring (EvidenceValidator)
- [x] Precise source traceability & page number tracking
- [x] Interactive highlighted HTML report output
- [x] Site-wide deep scraping of VBKB & Reddit
- [x] Automated knowledge insight processing
- [x] Install Ollama + mistral:7b and establish LLM-active baseline
- [x] Fix TimeoutError crash when Ollama is under concurrent load
- [x] Pull mistral-nemo:12b and re-baseline with 16GB model
- [x] Fix chronicity to be claim-level (date extraction within ±500 chars of condition mention)
- [x] Add `--service-start` / `--service-end` CLI flags and inject into LLM prompts for in-service event detection
- [x] Expand evidence snippet window (80 → 300 chars) for ClaimMapper
- [x] Add LAB_NEGATIVE category to ContextValidator prompt to catch negative lab results
- [x] Multi-document pipeline run — `run_multi_pipeline()` with cross-file Caluza scoring
- [x] Run `run_multi_pipeline` across AWP + JLV + HAIMS for first cross-file Caluza baseline
- [x] Parallelize LLM calls in `filter_claims()` and `score_claims()` with `ThreadPoolExecutor`
- [ ] Nexus search pass — wider window or C&P-targeted second LLM call to lift D grades to A/B
- [ ] Implement JSL container integration
- [ ] Tiered model support / `--model` CLI flag with RAM auto-detection
