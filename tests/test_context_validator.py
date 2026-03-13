from src.context_validator import ContextValidator

def test_context_validator_filter():
    validator = ContextValidator()
    
    # Mock LLM API logic for tests to avoid relying on actual Ollama
    # We will just override the validate_claim method for this unit test
    
    def mock_validate(condition, snippet):
        if "denies" in snippet.lower() or "negative" in snippet.lower():
            return {"category": "NEGATED", "reasoning": "Mock negated"}
        elif "family" in snippet.lower():
            return {"category": "FAMILY_HISTORY", "reasoning": "Mock family"}
        else:
            return {"category": "ACTIVE_DIAGNOSIS", "reasoning": "Mock active"}
            
    validator.validate_claim = mock_validate
    
    mock_claims = [
        {"condition": "Asthma", "evidence_snippet": "Patient denies history of asthma."},
        {"condition": "Diabetes", "evidence_snippet": "Family history of Diabetes."},
        {"condition": "Tinnitus", "evidence_snippet": "Patient complains of ringing in ears, diagnosed with Tinnitus."}
    ]
    
    valid, rejected = validator.filter_claims(mock_claims)
    
    assert len(valid) == 1, f"Expected 1 valid claim, got {len(valid)}"
    assert valid[0]["condition"] == "Tinnitus"
    assert valid[0]["context_category"] == "ACTIVE_DIAGNOSIS"
    
    assert len(rejected) == 2, f"Expected 2 rejected claims, got {len(rejected)}"
    
    print("Context validator tests passed!")

if __name__ == "__main__":
    test_context_validator_filter()
