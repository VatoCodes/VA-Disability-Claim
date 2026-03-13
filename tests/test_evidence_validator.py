"""
Tests for the EvidenceValidator module.

Covers:
- Caluza Triangle scoring (heuristic fallback, since Ollama may not be running)
- Chronicity date extraction and threshold evaluation
- Evidence gap identification
- Score-to-grade conversion
- Edge cases (empty claims, no dates, LLM unreachable)
"""

import pytest
from unittest.mock import patch, MagicMock
import json

from src.evidence_validator import EvidenceValidator


# ======================================================================
# Fixtures
# ======================================================================

@pytest.fixture
def validator():
    """Create an EvidenceValidator instance."""
    return EvidenceValidator()


@pytest.fixture
def sample_claim_strong():
    """A claim with strong evidence across all Caluza elements."""
    return {
        "dc_code": "DC 6260",
        "condition": "Tinnitus",
        "confidence": 95,
        "matched_keyword": "ringing",
        "evidence_snippet": (
            "Patient diagnosed with chronic bilateral tinnitus during active duty "
            "at Fort Carson. Constant ringing in both ears began after flightline "
            "duty exposure. Audiologist states condition is at least as likely as not "
            "related to military noise exposure during service."
        ),
        "common_source": "AWP",
        "is_chronic": False,
        "found_in": ["AWP"],
    }


@pytest.fixture
def sample_claim_weak():
    """A claim with only a keyword match, no Caluza elements."""
    return {
        "dc_code": "DC 6260",
        "condition": "Tinnitus",
        "confidence": 87,
        "matched_keyword": "ringing",
        "evidence_snippet": "phone was ringing in the background during visit",
        "common_source": "HAIMS",
        "is_chronic": False,
        "found_in": ["HAIMS"],
    }


@pytest.fixture
def text_with_dates():
    """Clinical text containing dates spanning 20 months."""
    return (
        "Visit date: 03/15/2019 — Patient presents with lower back pain.\n"
        "Follow-up: 11/22/2020 — Pain persists, MRI ordered.\n"
        "Referral: 01/10/2021 — Orthopedic consultation scheduled.\n"
    )


@pytest.fixture
def text_without_dates():
    """Clinical text with no recognizable dates."""
    return (
        "Patient complains of constant ringing in both ears.\n"
        "Reports worsening over the past several years.\n"
    )


# ======================================================================
# Test: Date Extraction
# ======================================================================
class TestDateExtraction:
    def test_extracts_mm_dd_yyyy(self, validator):
        text = "Visit: 03/15/2019 and follow-up 11/22/2020"
        dates = validator._extract_dates(text)
        assert len(dates) == 2
        assert dates[0].year == 2019
        assert dates[1].year == 2020

    def test_extracts_yyyy_mm_dd(self, validator):
        text = "Date: 2019-03-15 next: 2020-11-22"
        dates = validator._extract_dates(text)
        assert len(dates) == 2

    def test_extracts_dd_mmm_yyyy(self, validator):
        text = "Seen on 15 Mar 2019 and again 22 Nov 2020"
        dates = validator._extract_dates(text)
        assert len(dates) == 2

    def test_extracts_mmm_dd_yyyy(self, validator):
        text = "Mar 15, 2019 consultation. Nov 22, 2020 follow-up."
        dates = validator._extract_dates(text)
        assert len(dates) == 2

    def test_no_dates_returns_empty(self, validator):
        dates = validator._extract_dates("No dates here at all.")
        assert len(dates) == 0

    def test_deduplicates_dates(self, validator):
        text = "Seen 03/15/2019 and again 03/15/2019 same day."
        dates = validator._extract_dates(text)
        assert len(dates) == 1

    def test_rejects_unreasonable_years(self, validator):
        text = "Date: 01/01/1800 and 01/01/2099"
        dates = validator._extract_dates(text)
        assert len(dates) == 0


# ======================================================================
# Test: Chronicity Evaluation
# ======================================================================
class TestChronicity:
    def test_chronic_with_6_plus_months(self, validator):
        from datetime import datetime
        dates = [datetime(2019, 3, 15), datetime(2020, 11, 22)]
        result = validator._evaluate_chronicity(dates)
        assert result["is_chronic"] is True
        assert result["span_months"] == 20
        assert len(result["dates_found"]) == 2

    def test_not_chronic_under_6_months(self, validator):
        from datetime import datetime
        dates = [datetime(2020, 1, 1), datetime(2020, 4, 1)]
        result = validator._evaluate_chronicity(dates)
        assert result["is_chronic"] is False
        assert result["span_months"] == 3

    def test_single_date_not_chronic(self, validator):
        from datetime import datetime
        dates = [datetime(2020, 6, 15)]
        result = validator._evaluate_chronicity(dates)
        assert result["is_chronic"] is False
        assert result["span_months"] == 0

    def test_no_dates_not_chronic(self, validator):
        result = validator._evaluate_chronicity([])
        assert result["is_chronic"] is False
        assert result["span_months"] == 0
        assert len(result["dates_found"]) == 0

    def test_exactly_6_months_is_chronic(self, validator):
        from datetime import datetime
        dates = [datetime(2020, 1, 1), datetime(2020, 7, 1)]
        result = validator._evaluate_chronicity(dates)
        assert result["is_chronic"] is True
        assert result["span_months"] == 6


# ======================================================================
# Test: Heuristic Caluza (Fallback)
# ======================================================================
class TestHeuristicCaluza:
    def test_strong_evidence_all_elements(self, validator, sample_claim_strong):
        result = validator._heuristic_caluza(
            sample_claim_strong["condition"],
            sample_claim_strong["evidence_snippet"],
        )
        assert result["current_diagnosis"]["found"] is True
        assert result["in_service_event"]["found"] is True
        assert result["medical_nexus"]["found"] is True

    def test_weak_evidence_no_elements(self, validator, sample_claim_weak):
        result = validator._heuristic_caluza(
            sample_claim_weak["condition"],
            sample_claim_weak["evidence_snippet"],
        )
        # "ringing" alone shouldn't trigger diagnosis/service/nexus
        assert result["in_service_event"]["found"] is False
        assert result["medical_nexus"]["found"] is False

    def test_diagnosis_only(self, validator):
        result = validator._heuristic_caluza(
            "PTSD",
            "Patient diagnosed with PTSD. Reports nightmares and hypervigilance.",
        )
        assert result["current_diagnosis"]["found"] is True
        assert result["medical_nexus"]["found"] is False

    def test_service_keywords(self, validator):
        result = validator._heuristic_caluza(
            "Tinnitus",
            "Patient stationed at Fort Hood reports ringing during deployment.",
        )
        assert result["in_service_event"]["found"] is True

    def test_nexus_keywords(self, validator):
        result = validator._heuristic_caluza(
            "Tinnitus",
            "Condition is at least as likely as not due to noise exposure.",
        )
        assert result["medical_nexus"]["found"] is True


# ======================================================================
# Test: LLM Fallback (Ollama unreachable)
# ======================================================================
class TestLLMFallback:
    def test_uses_heuristic_when_llm_down(self, validator, sample_claim_strong):
        """When LLM is unreachable, should fall back to heuristics, not crash."""
        # Use a bogus URL
        validator.api_url = "http://localhost:99999/api/generate"
        result = validator._evaluate_caluza(
            sample_claim_strong["condition"],
            sample_claim_strong["evidence_snippet"],
        )
        # Should still get a result from heuristic fallback
        assert "current_diagnosis" in result
        assert "in_service_event" in result
        assert "medical_nexus" in result


# ======================================================================
# Test: Evidence Gaps
# ======================================================================
class TestGaps:
    def test_all_gaps_when_nothing_found(self, validator):
        caluza = {
            "current_diagnosis": {"found": False, "confidence": 0, "reasoning": ""},
            "in_service_event": {"found": False, "confidence": 0, "reasoning": ""},
            "medical_nexus": {"found": False, "confidence": 0, "reasoning": ""},
        }
        chronicity = {"is_chronic": False, "span_months": 0, "dates_found": []}
        gaps = validator._identify_gaps(caluza, chronicity)
        assert len(gaps) == 4  # diagnosis + service + nexus + chronicity

    def test_no_gaps_when_all_found(self, validator):
        caluza = {
            "current_diagnosis": {"found": True, "confidence": 90, "reasoning": ""},
            "in_service_event": {"found": True, "confidence": 85, "reasoning": ""},
            "medical_nexus": {"found": True, "confidence": 80, "reasoning": ""},
        }
        chronicity = {"is_chronic": True, "span_months": 12, "dates_found": ["2019-01-01", "2020-01-01"]}
        gaps = validator._identify_gaps(caluza, chronicity)
        assert len(gaps) == 0

    def test_partial_gaps(self, validator):
        caluza = {
            "current_diagnosis": {"found": True, "confidence": 90, "reasoning": ""},
            "in_service_event": {"found": False, "confidence": 0, "reasoning": ""},
            "medical_nexus": {"found": False, "confidence": 0, "reasoning": ""},
        }
        chronicity = {"is_chronic": True, "span_months": 8, "dates_found": []}
        gaps = validator._identify_gaps(caluza, chronicity)
        assert len(gaps) == 2  # service + nexus, chronicity is OK
        assert any("in-service" in g.lower() or "buddy" in g.lower() for g in gaps)
        assert any("nexus" in g.lower() for g in gaps)


# ======================================================================
# Test: Grade Conversion
# ======================================================================
class TestGrades:
    def test_grade_a(self, validator):
        assert validator._score_to_grade(85) == "A"
        assert validator._score_to_grade(100) == "A"

    def test_grade_b(self, validator):
        assert validator._score_to_grade(70) == "B"
        assert validator._score_to_grade(84) == "B"

    def test_grade_c(self, validator):
        assert validator._score_to_grade(55) == "C"
        assert validator._score_to_grade(69) == "C"

    def test_grade_d(self, validator):
        assert validator._score_to_grade(40) == "D"
        assert validator._score_to_grade(54) == "D"

    def test_grade_f(self, validator):
        assert validator._score_to_grade(0) == "F"
        assert validator._score_to_grade(39) == "F"


# ======================================================================
# Test: Full score_claims Integration
# ======================================================================
class TestScoreClaims:
    def test_scores_empty_list(self, validator):
        result = validator.score_claims([], "Some text")
        assert result == []

    def test_adds_evidence_fields(self, validator, sample_claim_strong):
        """Ensure all expected fields are added to claim dicts."""
        # Use heuristic fallback (no LLM)
        validator.api_url = "http://localhost:99999/api/generate"
        # Text includes matched_keyword "ringing" near the dates so scoped
        # chronicity (±500 chars) captures them correctly.
        text_with_keyword_and_dates = (
            "Visit date: 03/15/2019 — ringing in ears noted.\n"
            "Follow-up: 11/22/2020 — ringing in ears persists, audiologist ordered.\n"
            "Referral: 01/10/2021 — ringing confirmed at tinnitus consultation.\n"
        )
        claims = [sample_claim_strong]
        result = validator.score_claims(claims, text_with_keyword_and_dates)

        assert len(result) == 1
        claim = result[0]
        assert "evidence_score" in claim
        assert "evidence_grade" in claim
        assert "caluza" in claim
        assert "chronicity" in claim
        assert "evidence_gaps" in claim
        assert isinstance(claim["evidence_score"], int)
        assert claim["evidence_grade"] in ("A", "B", "C", "D", "F")
        assert claim["chronicity"]["is_chronic"] is True  # dates span 20+ months

    def test_weak_claim_gets_low_score(self, validator, sample_claim_weak, text_without_dates):
        """Weak evidence should produce a low score."""
        validator.api_url = "http://localhost:99999/api/generate"
        claims = [sample_claim_weak]
        result = validator.score_claims(claims, text_without_dates)

        claim = result[0]
        assert claim["evidence_score"] < 50
        assert claim["evidence_grade"] in ("D", "F")
        assert len(claim["evidence_gaps"]) > 0


# ======================================================================
# Test: Claim-level chronicity (scoped ±500 char window)
# ======================================================================
class TestClaimLevelChronicity:
    def test_extract_claim_window_found(self, validator):
        text = "Some prefix text. Patient has tinnitus. Some suffix text."
        window = validator._extract_claim_window(text, "tinnitus", window=50)
        assert "tinnitus" in window

    def test_extract_claim_window_not_found(self, validator):
        window = validator._extract_claim_window("no keyword here", "missing", window=500)
        assert window == ""

    def test_extract_claim_window_empty_keyword(self, validator):
        text = "Some text"
        window = validator._extract_claim_window(text, "", window=500)
        assert window == text

    def test_scoped_window_excludes_distant_dates(self, validator):
        """Dates outside ±500 chars of the keyword should not affect chronicity."""
        # 300 "x " tokens ≈ 600 chars of padding on each side
        padding = "x " * 300
        text = f"Visit 01/01/2010. {padding}tinnitus mentioned here.{padding}Follow-up 01/01/2020."
        window = validator._extract_claim_window(text, "tinnitus", window=500)
        dates = validator._extract_dates(window)
        # Neither 2010 nor 2020 dates should be inside the ±500 char window
        assert all(d.year not in (2010, 2020) for d in dates)

    def test_scoped_window_includes_nearby_dates(self, validator):
        """Dates within ±500 chars of the keyword should be captured."""
        text = "Visit 03/15/2019. Diagnosed with tinnitus. Follow-up 01/01/2020."
        window = validator._extract_claim_window(text, "tinnitus", window=500)
        dates = validator._extract_dates(window)
        assert len(dates) >= 2

    def test_score_claims_uses_scoped_chronicity(self, validator):
        """score_claims should assign chronicity based on nearby dates only."""
        validator.api_url = "http://localhost:99999/api/generate"
        padding = "x " * 300
        # Dates far from "tinnitus" keyword
        full_text = f"Visit 01/01/2010. {padding}Tinnitus here.{padding}Follow-up 01/01/2020."
        claim = {
            "dc_code": "DC 6260",
            "condition": "Tinnitus",
            "confidence": 90,
            "matched_keyword": "tinnitus",
            "evidence_snippet": "Tinnitus here.",
            "common_source": "AWP",
            "is_chronic": False,
            "found_in": ["AWP"],
        }
        result = validator.score_claims([claim], full_text)
        # Scoped window should find no dates → not chronic
        assert result[0]["chronicity"]["is_chronic"] is False
