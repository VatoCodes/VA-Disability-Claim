from src.mapper import ClaimMapper
from pathlib import Path
import json
import tempfile
import os

def test_page_number_extraction():
    # Setup mock master list
    mock_master_list = {
        "DC 1111": {
            "condition": "Test Condition",
            "keywords": ["test condition"],
            "common_source": "AWP"
        }
    }
    
    with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
        json.dump(mock_master_list, f)
        mock_path = f.name
        
    try:
        mapper = ClaimMapper(mock_path)
        
        # Mock text with page markers
        mock_text = """
[PAGE 1]
Patient information. No relevant data here.

[PAGE 2]
The patient was diagnosed with a test condition in 2020.
He has been managing it well.

[PAGE 3]
Additional notes and follow-up.
"""
        
        # Test snippet extraction manually
        snippet, page_num = mapper._extract_snippet(mock_text, "test condition", context_chars=30)
        
        assert page_num == "2", f"Expected page 2, got {page_num}"
        assert "test condition" in snippet, f"Snippet missing keyword: {snippet}"
        
        # Test full claim extraction
        claims = mapper.find_potential_claims(mock_text, threshold=90)
        assert len(claims) == 1
        assert "Page 2" in claims[0]["evidence_snippet"]
        assert "page_numbers" in claims[0], "Missing page_numbers field"
        assert "2" in claims[0]["page_numbers"], f"Expected page '2' in {claims[0]['page_numbers']}"

        print("Page number extraction tests passed!")
        
    finally:
        os.remove(mock_path)

if __name__ == "__main__":
    test_page_number_extraction()
