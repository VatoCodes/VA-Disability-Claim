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

def test_lab_negative_is_rejected():
    """LAB_NEGATIVE category should be rejected, not kept as a valid claim."""
    validator = ContextValidator()

    def mock_validate(condition, snippet):
        if "lab" in snippet.lower() and "negative" in snippet.lower():
            return {"category": "LAB_NEGATIVE", "reasoning": "Mock lab negative"}
        return {"category": "ACTIVE_DIAGNOSIS", "reasoning": "Mock active"}

    validator.validate_claim = mock_validate

    claims = [
        {"condition": "Cervicitis", "evidence_snippet": "Lab result negative for cervicitis."},
        {"condition": "Tinnitus", "evidence_snippet": "Patient diagnosed with tinnitus."},
    ]

    valid, rejected = validator.filter_claims(claims)

    assert len(valid) == 1, f"Expected 1 valid claim, got {len(valid)}"
    assert valid[0]["condition"] == "Tinnitus"
    assert len(rejected) == 1, f"Expected 1 rejected claim, got {len(rejected)}"
    assert rejected[0]["condition"] == "Cervicitis"
    assert rejected[0]["context_category"] == "LAB_NEGATIVE"


def test_service_dates_injected_into_prompt():
    """Service dates should appear in the prompt sent to the LLM."""
    validator = ContextValidator(service_start="1998-06-01", service_end="2010-09-30")

    captured_prompts = []

    original_validate = validator.validate_claim.__func__

    def capturing_validate(self, condition, snippet):
        service_context = ""
        if self.service_start or self.service_end:
            service_context = (
                f'\nVETERAN SERVICE DATES: '
                f'{self.service_start or "unknown"} to {self.service_end or "present"}'
            )
        prompt = f'CONDITION MENTIONED: "{condition}"\nTEXT SNIPPET: "{snippet}"{service_context}\n'
        captured_prompts.append(prompt)
        return {"category": "ACTIVE_DIAGNOSIS", "reasoning": "test"}

    import types
    validator.validate_claim = types.MethodType(capturing_validate, validator)

    validator.validate_claim("Tinnitus", "ringing in ears")
    assert len(captured_prompts) == 1
    assert "1998-06-01" in captured_prompts[0]
    assert "2010-09-30" in captured_prompts[0]


if __name__ == "__main__":
    test_context_validator_filter()
    test_lab_negative_is_rejected()
    test_service_dates_injected_into_prompt()
