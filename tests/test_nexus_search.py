
import json
import pytest
from pathlib import Path
from src.mapper import ClaimMapper
from src.evidence_validator import EvidenceValidator

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MASTER_LIST_PATH = PROJECT_ROOT / "config" / "va_master_list.json"
TRUTH_PATH = PROJECT_ROOT / "config" / "test_truth.json"

@pytest.fixture
def nexus_test_text():
    """
    Test text where the diagnosis and nexus are separated by significant distance.
    This simulates a real multi-page document where a keyword match might not
    capture the nexus statement in a single snippet.
    """
    padding = "Routine clinical data. " * 50  # ~1100 characters of padding
    return (
        "CHIEF COMPLAINT: Patient reports constant ringing in both ears (Tinnitus).\n"
        f"{padding}\n"
        "PHYSICAL EXAM: Normal. NO other issues noted.\n"
        f"{padding}\n"
        "NEXUS STATEMENT: After reviewing service records, the veteran's tinnitus is "
        "at least as likely as not related to their flightline duty during service."
    )

def test_nexus_search_baseline(nexus_test_text):
    """
    Check if the current pipeline finds the nexus when it's far from the keyword.
    """
    mapper = ClaimMapper(MASTER_LIST_PATH)
    validator = EvidenceValidator()
    
    # 1. Find claims
    claims = mapper.find_potential_claims(nexus_test_text)
    tinnitus_claim = next((c for c in claims if c["dc_code"] == "DC 6260"), None)
    
    assert tinnitus_claim is not None, "Should find Tinnitus claim"
    
    # 2. Score claims
    # Note: Using heuristic fallback if Ollama is down
    scored_claims = validator.score_claims([tinnitus_claim], nexus_test_text)
    final_claim = scored_claims[0]
    
    nexus_found = final_claim["caluza"]["medical_nexus"]["found"]
    print(f"\nBaseline Nexus Found: {nexus_found}")
    print(f"Snippet used: {final_claim['evidence_snippet'][:200]}...")
    
    # If this fails, it proves we need the 'Nexus search pass' (wider search)
    assert nexus_found is True, "Baseline should ideally find the nexus"

if __name__ == "__main__":
    # If run directly, show what happens
    text = (
        "CHIEF COMPLAINT: Patient reports constant ringing in both ears (Tinnitus).\n"
        + ("Padding. " * 40) +
        "\nNEXUS STATEMENT: Veteran's tinnitus is at least as likely as not related to service."
    )
    m = ClaimMapper(MASTER_LIST_PATH)
    v = EvidenceValidator()
    c = m.find_potential_claims(text)
    res = v.score_claims(c, text)
    print(json.dumps(res, indent=2))
