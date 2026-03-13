"""
Unit tests for the VA Claims Privacy Engine.

Tests cover:
- Record-type identification (AWP/HAIMS/JLV detection)
- MilitaryRedactionValidator (weighted privacy scoring)
- ClaimMapper (fuzzy matching to VA Diagnostic Codes)
- VeteranReportGenerator (report structure)

Note: Tests that require spacy/presidio or doctr are skipped
if those libraries are not available or incompatible with the current
Python version (e.g., Python 3.14 + pydantic v1).
"""

import json
from pathlib import Path

import pytest

# ======================================================================
# Fixtures
# ======================================================================

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MASTER_LIST_PATH = PROJECT_ROOT / "config" / "va_master_list.json"


def _can_import_presidio():
    """Check if presidio can be imported (fails on Python 3.14 due to spacy/pydantic v1)."""
    try:
        from presidio_analyzer import AnalyzerEngine  # noqa: F401
        return True
    except Exception:
        return False


def _can_import_doctr():
    """Check if doctr is installed."""
    try:
        from doctr.models import ocr_predictor  # noqa: F401
        return True
    except ImportError:
        return False


requires_presidio = pytest.mark.skipif(
    not _can_import_presidio(),
    reason="presidio not available (likely Python 3.14 / spacy incompatibility)",
)
requires_doctr = pytest.mark.skipif(
    not _can_import_doctr(),
    reason="doctr not installed",
)


@pytest.fixture
def truth_file(tmp_path):
    """Create a temporary ground-truth JSON file."""
    data = {
        "NAME": "Drew Romero",
        "SSN": "123-45-6789",
        "SERVICE_NUM": "RA12345678",
        "DOB": "01/01/1980",
        "LOCATION": "Fort Carson",
        "UNIT": "4th Infantry Division",
    }
    path = tmp_path / "test_truth.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


@pytest.fixture
def sample_raw_text():
    """Simulate raw OCR output from a HAIMS scan."""
    return (
        "HAIMS RECORD — Fort Carson Medical Center\n"
        "Patient: Drew Romero\n"
        "SSN: 123-45-6789\n"
        "Service Number: RA12345678\n"
        "DOB: 01/01/1980\n"
        "Unit: 4th Infantry Division\n"
        "\n"
        "CLINICAL ENCOUNTER NOTES:\n"
        "Patient complains of constant ringing in both ears after\n"
        "flightline duty. Also reports persistent lower back pain\n"
        "with decreased ROM of the lumbar spine and painful motion.\n"
        "X-ray shows narrowing of the L4-L5 disc space.\n"
        "Prescribed Sumatriptan for recurring prostrating head pain.\n"
        "Patient uses CPAP for diagnosed obstructive sleep apnea.\n"
        "Reports nightmares and hypervigilance consistent with PTSD.\n"
    )


@pytest.fixture
def sample_redacted_text():
    """Simulate text after successful PII redaction."""
    return (
        "HAIMS RECORD — <LOCATION>\n"
        "Patient: <PERSON>\n"
        "SSN: <MIL_ID>\n"
        "Service Number: <MIL_ID>\n"
        "DOB: <DATE_TIME>\n"
        "Unit: <ORGANIZATION>\n"
        "\n"
        "CLINICAL ENCOUNTER NOTES:\n"
        "Patient complains of constant ringing in both ears after\n"
        "flightline duty. Also reports persistent lower back pain\n"
        "with decreased ROM of the lumbar spine and painful motion.\n"
        "X-ray shows narrowing of the L4-L5 disc space.\n"
        "Prescribed Sumatriptan for recurring prostrating head pain.\n"
        "Patient uses CPAP for diagnosed obstructive sleep apnea.\n"
        "Reports nightmares and hypervigilance consistent with PTSD.\n"
    )


@pytest.fixture
def sample_leaked_text():
    """Simulate text with partial PII leak (SSN still visible)."""
    return (
        "HAIMS RECORD — <LOCATION>\n"
        "Patient: <PERSON>\n"
        "SSN: 123-45-6789\n"  # LEAKED!
        "Service Number: <MIL_ID>\n"
        "DOB: <DATE_TIME>\n"
        "Unit: 4th Infantry Division\n"  # LEAKED!
        "\n"
        "CLINICAL ENCOUNTER NOTES:\n"
        "Patient complains of constant ringing in both ears.\n"
    )


# ======================================================================
# Test: Record-Type Identification (no heavy deps)
# ======================================================================
class TestIngestion:
    def test_detect_awp(self):
        from src.ingestion import identify_record_type

        assert identify_record_type("AHLTA WEB PRINT - Encounter") == "AWP"

    def test_detect_haims(self):
        from src.ingestion import identify_record_type

        assert identify_record_type("HAIMS Record - Radiograph") == "HAIMS"

    def test_detect_jlv(self):
        from src.ingestion import identify_record_type

        assert identify_record_type("Joint Longitudinal Viewer - Pharmacy") == "JLV"

    def test_detect_unknown(self):
        from src.ingestion import identify_record_type

        assert identify_record_type("Random document text") == "UNKNOWN"

    def test_case_insensitive(self):
        from src.ingestion import identify_record_type

        assert identify_record_type("haims record lower case") == "HAIMS"

    def test_awp_shorthand(self):
        from src.ingestion import identify_record_type

        assert identify_record_type("AWP encounter note for patient") == "AWP"


# ======================================================================
# Test: Custom Military Recognizers (requires presidio/spacy)
# ======================================================================
@requires_presidio
class TestRecognizers:
    def test_ssn_dashed_pattern(self):
        from src.recognizers import service_num_recognizer

        results = service_num_recognizer.analyze(
            "SSN: 123-45-6789", entities=["MIL_ID"]
        )
        assert len(results) > 0
        assert results[0].entity_type == "MIL_ID"

    def test_service_number_pattern(self):
        from src.recognizers import service_num_recognizer

        results = service_num_recognizer.analyze(
            "Service Number: RA12345678", entities=["MIL_ID"]
        )
        assert len(results) > 0

    def test_facility_pattern(self):
        from src.recognizers import facility_recognizer

        results = facility_recognizer.analyze(
            "Report from VAMC Denver", entities=["LOCATION"]
        )
        assert len(results) > 0
        assert results[0].entity_type == "LOCATION"

    def test_fort_base_pattern(self):
        from src.recognizers import facility_recognizer

        results = facility_recognizer.analyze(
            "Stationed at Fort Hood", entities=["LOCATION"]
        )
        assert len(results) > 0


# ======================================================================
# Test: MilitaryRedactionValidator
# ======================================================================
class TestValidator:
    def test_perfect_redaction(self, truth_file, sample_raw_text, sample_redacted_text):
        from src.validator import MilitaryRedactionValidator

        validator = MilitaryRedactionValidator()
        results, score = validator.validate(
            sample_raw_text, sample_redacted_text, truth_file
        )
        assert score == 100.0
        assert len(results["failed"]) == 0

    def test_leaked_pii_detected(self, truth_file, sample_raw_text, sample_leaked_text):
        from src.validator import MilitaryRedactionValidator

        validator = MilitaryRedactionValidator()
        results, score = validator.validate(
            sample_raw_text, sample_leaked_text, truth_file
        )
        assert score < 100.0
        assert len(results["failed"]) > 0

    def test_jsl_upgrade_suggestion(
        self, truth_file, sample_raw_text, sample_leaked_text
    ):
        from src.validator import MilitaryRedactionValidator

        validator = MilitaryRedactionValidator()
        results, score = validator.validate(
            sample_raw_text, sample_leaked_text, truth_file
        )
        # SSN (1.0) + UNIT (0.5) leaked out of total 4.1
        # Score = 100 - (1.5/4.1 * 100) ≈ 63.4%
        assert score < 95.0
        assert any("JSL" in w for w in results["warnings"])

    def test_custom_weights(self, truth_file, sample_raw_text, sample_leaked_text):
        from src.validator import MilitaryRedactionValidator

        # All equal weights
        custom_weights = {k: 1.0 for k in ["NAME", "SSN", "SERVICE_NUM", "DOB", "LOCATION", "UNIT"]}
        validator = MilitaryRedactionValidator(weights=custom_weights)
        results, score = validator.validate(
            sample_raw_text, sample_leaked_text, truth_file
        )
        # SSN + UNIT leaked = 2 out of 6 total = 66.67%
        assert 60.0 < score < 70.0

    def test_missing_truth_file(self, sample_raw_text, sample_redacted_text):
        from src.validator import MilitaryRedactionValidator

        validator = MilitaryRedactionValidator()
        with pytest.raises(FileNotFoundError):
            validator.validate(
                sample_raw_text, sample_redacted_text, "/nonexistent/path.json"
            )


# ======================================================================
# Test: ClaimMapper (Fuzzy Matching)
# ======================================================================
class TestMapper:
    def test_finds_tinnitus(self, sample_redacted_text):
        from src.mapper import ClaimMapper

        mapper = ClaimMapper(MASTER_LIST_PATH)
        claims = mapper.find_potential_claims(sample_redacted_text)
        dc_codes = [c["dc_code"] for c in claims]
        assert "DC 6260" in dc_codes  # Tinnitus

    def test_finds_back_condition(self, sample_redacted_text):
        from src.mapper import ClaimMapper

        mapper = ClaimMapper(MASTER_LIST_PATH)
        claims = mapper.find_potential_claims(sample_redacted_text)
        dc_codes = [c["dc_code"] for c in claims]
        # Should find lumbosacral strain or degenerative arthritis
        assert "DC 5237" in dc_codes or "DC 5242" in dc_codes

    def test_finds_sleep_apnea(self, sample_redacted_text):
        from src.mapper import ClaimMapper

        mapper = ClaimMapper(MASTER_LIST_PATH)
        claims = mapper.find_potential_claims(sample_redacted_text)
        dc_codes = [c["dc_code"] for c in claims]
        assert "DC 6847" in dc_codes  # Sleep Apnea

    def test_finds_ptsd(self, sample_redacted_text):
        from src.mapper import ClaimMapper

        mapper = ClaimMapper(MASTER_LIST_PATH)
        claims = mapper.find_potential_claims(sample_redacted_text)
        dc_codes = [c["dc_code"] for c in claims]
        assert "DC 9411" in dc_codes  # PTSD

    def test_finds_migraines(self, sample_redacted_text):
        from src.mapper import ClaimMapper

        mapper = ClaimMapper(MASTER_LIST_PATH)
        claims = mapper.find_potential_claims(sample_redacted_text)
        dc_codes = [c["dc_code"] for c in claims]
        assert "DC 8100" in dc_codes  # Migraines

    def test_ocr_typo_fuzzy_match(self):
        """Simulate an OCR typo: 'tinnituss' should still match Tinnitus."""
        from src.mapper import ClaimMapper

        mapper = ClaimMapper(MASTER_LIST_PATH)
        text = "Patient complains of constant tinnituss and lumbar pain."
        claims = mapper.find_potential_claims(text)
        dc_codes = [c["dc_code"] for c in claims]
        assert "DC 6260" in dc_codes

    def test_threshold_filtering(self, sample_redacted_text):
        from src.mapper import ClaimMapper

        mapper = ClaimMapper(MASTER_LIST_PATH)
        # Very high threshold should return fewer/no results
        high_thresh_claims = mapper.find_potential_claims(
            sample_redacted_text, threshold=100
        )
        normal_claims = mapper.find_potential_claims(
            sample_redacted_text, threshold=85
        )
        assert len(high_thresh_claims) <= len(normal_claims)

    def test_evidence_snippet_present(self, sample_redacted_text):
        from src.mapper import ClaimMapper

        mapper = ClaimMapper(MASTER_LIST_PATH)
        claims = mapper.find_potential_claims(sample_redacted_text)
        for claim in claims:
            assert "evidence_snippet" in claim

    def test_sorted_by_confidence(self, sample_redacted_text):
        from src.mapper import ClaimMapper

        mapper = ClaimMapper(MASTER_LIST_PATH)
        claims = mapper.find_potential_claims(sample_redacted_text)
        if len(claims) > 1:
            for i in range(len(claims) - 1):
                assert claims[i]["confidence"] >= claims[i + 1]["confidence"]


# ======================================================================
# Test: VeteranReportGenerator
# ======================================================================
class TestReportGenerator:
    def test_report_contains_header(self):
        from src.report import VeteranReportGenerator

        gen = VeteranReportGenerator()
        report = gen.create_report([], 100.0, {"AWP": 1})
        assert "VA DISABILITY POTENTIAL REPORT" in report

    def test_report_contains_claims(self):
        from src.report import VeteranReportGenerator

        gen = VeteranReportGenerator()
        claims = [
            {
                "dc_code": "DC 6260",
                "condition": "Tinnitus",
                "confidence": 95,
                "matched_keyword": "ringing",
                "evidence_snippet": "constant ringing in both ears",
                "common_source": "JLV/AWP",
            }
        ]
        report = gen.create_report(claims, 98.5, {"HAIMS": 5, "JLV": 1})
        assert "Tinnitus" in report
        assert "DC 6260" in report
        assert "95%" in report

    def test_report_privacy_fail_warning(self):
        from src.report import VeteranReportGenerator

        gen = VeteranReportGenerator()
        report = gen.create_report([], 80.0, {"AWP": 1})
        assert "FAIL" in report

    def test_report_privacy_pass(self):
        from src.report import VeteranReportGenerator

        gen = VeteranReportGenerator()
        report = gen.create_report([], 99.0, {"AWP": 1})
        assert "PASS" in report

    def test_report_no_claims_message(self):
        from src.report import VeteranReportGenerator

        gen = VeteranReportGenerator()
        report = gen.create_report([], 100.0, {"AWP": 1})
        assert "No matches found" in report

    def test_report_disclaimer(self):
        from src.report import VeteranReportGenerator

        gen = VeteranReportGenerator()
        report = gen.create_report([], 100.0, {"AWP": 1})
        assert "DISCLAIMER" in report

    def test_html_report_structure(self):
        from src.report import VeteranReportGenerator

        gen = VeteranReportGenerator()
        html = gen.create_html_report([], 100.0, {"AWP": 1})
        assert "<!DOCTYPE html>" in html
        assert "VA Disability Potential Report" in html
        assert "No matches found" in html
        assert "Disclaimer" in html

    def test_html_report_contains_claims(self):
        from src.report import VeteranReportGenerator

        gen = VeteranReportGenerator()
        claims = [
            {
                "dc_code": "DC 6260",
                "condition": "Tinnitus",
                "confidence": 95,
                "matched_keyword": "ringing",
                "evidence_snippet": "constant ringing in both ears",
                "common_source": "JLV/AWP",
                "evidence_grade": "B",
                "evidence_score": 72,
                "page_numbers": ["2", "5"],
                "caluza": {
                    "current_diagnosis": {"found": True, "confidence": 80, "snippet": ""},
                    "in_service_event": {"found": True, "confidence": 60, "snippet": ""},
                    "medical_nexus": {"found": False, "confidence": 0, "snippet": ""},
                },
                "chronicity": {"dates_found": ["2019-03-15", "2020-01-10"], "span_months": 10, "is_chronic": True},
                "evidence_gaps": ["No medical nexus found"],
            }
        ]
        html = gen.create_html_report(claims, 98.5, {"HAIMS": 5})
        assert "Tinnitus" in html
        assert "DC 6260" in html
        assert "<mark>ringing</mark>" in html
        assert "2, 5" in html
        assert "grade-b" in html

    def test_html_report_privacy_fail(self):
        from src.report import VeteranReportGenerator

        gen = VeteranReportGenerator()
        html = gen.create_html_report([], 80.0, {"AWP": 1})
        assert "fail" in html.lower()
        assert "JSL" in html

    def test_html_report_escapes_html(self):
        from src.report import VeteranReportGenerator

        gen = VeteranReportGenerator()
        claims = [
            {
                "dc_code": "DC 9999",
                "condition": "Test <script>alert(1)</script>",
                "confidence": 90,
                "matched_keyword": "test",
                "evidence_snippet": "<b>injected</b>",
                "common_source": "AWP",
            }
        ]
        html = gen.create_html_report(claims, 100.0, {"AWP": 1})
        # The injected script/html should be escaped in claim content
        assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
        assert "&lt;b&gt;injected&lt;/b&gt;" in html
