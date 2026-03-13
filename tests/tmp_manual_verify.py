import sys
from pathlib import Path

sys.path.append(str(Path(__file__).parent.parent / "src"))
from mapper import ClaimMapper

def manual_verify():
    # We will instantiate the ClaimMapper and provide it text
    # containing laymen terms to see if it maps to the correct DC.
    mapper = ClaimMapper(Path(__file__).parent.parent / "config" / "va_master_list.json")
    
    # Normally "low mood" or "depression" wouldn't match "Major Depressive Disorder" well unless they are in the list.
    # Let's inject a mock keyword for "Major Depressive Disorder" into the in-memory master list.
    
    # First, let's find the DC for Major Depressive Disorder (usually DC 9434)
    target_dc = None
    for dc, entry in mapper.master_list.items():
        if "depressive" in entry["condition"].lower():
            target_dc = dc
            break
            
    if not target_dc:
        print("Could not find Depressive Disorder in master list.")
        return
        
    print(f"Testing against {target_dc}: {mapper.master_list[target_dc]['condition']}")
    
    # Inject mock keyword
    mapper.master_list[target_dc]["keywords"].append("feeling down all the time")
    mapper.master_list[target_dc]["keywords"].append("mdd")
    
    # Test text
    test_text = "Patient presents today reporting feeling down all the time and was previously diagnosed with mdd."
    
    claims = mapper.find_potential_claims(test_text)
    
    print("\nMatches found:")
    for claim in claims:
        print(f"- {claim['condition']} (Score: {claim['confidence']}) [Matched: {claim['matched_keyword']}]")
        
if __name__ == "__main__":
    manual_verify()
