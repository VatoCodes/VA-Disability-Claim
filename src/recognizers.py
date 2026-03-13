"""
Custom Presidio PatternRecognizer instances for military-specific PII.

Detects:
- MIL_ID: Service Number / SSN variants common in legacy HAIMS documents
- LOCATION: Military facility headers (VAMC, MTF, BAMC, WAMC, etc.)
"""

from presidio_analyzer import Pattern, PatternRecognizer

# ---------------------------------------------------------------------------
# Service Number / SSN Pattern
# Matches: 123-45-6789, 123456789, RA12345678 (Army service numbers)
# ---------------------------------------------------------------------------
service_num_patterns = [
    Pattern(
        name="ssn_dashed",
        regex=r"\b\d{3}-\d{2}-\d{4}\b",
        score=0.85,
    ),
    Pattern(
        name="ssn_continuous",
        regex=r"\b\d{9}\b",
        score=0.6,
    ),
    Pattern(
        name="army_service_num",
        regex=r"\b(RA|ER|US|NG|AF|O)\d{7,8}\b",
        score=0.8,
    ),
]

service_num_recognizer = PatternRecognizer(
    supported_entity="MIL_ID",
    name="MilitaryServiceNumberRecognizer",
    patterns=service_num_patterns,
)

# ---------------------------------------------------------------------------
# Military Facility / Location Pattern
# Matches: "VAMC Denver", "MTF Hood", "BAMC San Antonio", etc.
# ---------------------------------------------------------------------------
facility_patterns = [
    Pattern(
        name="mil_facility_header",
        regex=r"(VAMC|MTF|BAMC|WAMC|NH|WRNMMC|MAMC|DACH|Branch Clinic)\s+[A-Za-z]+",
        score=0.6,
    ),
    Pattern(
        name="fort_base",
        regex=r"(Fort|Camp|Joint Base|NAS|AFB|MCAS|MCB)\s+[A-Za-z]+",
        score=0.6,
    ),
]

facility_recognizer = PatternRecognizer(
    supported_entity="LOCATION",
    name="MilitaryFacilityRecognizer",
    patterns=facility_patterns,
)

# ---------------------------------------------------------------------------
# Unit Identification Code (UIC) Pattern
# Matches: W1A2B3, WABCDE (6-character military UIC)
# ---------------------------------------------------------------------------
uic_patterns = [
    Pattern(
        name="uic_code",
        regex=r"\bW[A-Z0-9]{5}\b",
        score=0.5,
    ),
]

uic_recognizer = PatternRecognizer(
    supported_entity="MIL_ID",
    name="UICRecognizer",
    patterns=uic_patterns,
)

# Convenience list for bulk registration
ALL_MILITARY_RECOGNIZERS = [
    service_num_recognizer,
    facility_recognizer,
    uic_recognizer,
]
