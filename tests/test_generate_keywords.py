import pytest
import json
import urllib.request
from unittest.mock import patch, MagicMock
from pathlib import Path

# Add tools to path to import generate_keywords
import sys
sys.path.append(str(Path(__file__).parent.parent))

from tools.generate_keywords import query_llm_for_keywords

def test_query_llm_success():
    """Test successful LLM query and parsing of keywords."""
    mock_response = MagicMock()
    # Mock the context manager __enter__
    mock_enter = MagicMock()
    mock_response.__enter__.return_value = mock_enter
    
    mock_read = MagicMock()
    mock_read.decode.return_value = json.dumps({
        "response": json.dumps({"keywords": ["depression", "mdd", "low mood"]})
    })
    mock_enter.read.return_value = mock_read
    
    with patch("urllib.request.urlopen", return_value=mock_response):
        keywords = query_llm_for_keywords("Major Depressive Disorder")
        assert len(keywords) == 3
        assert "depression" in keywords
        assert "mdd" in keywords

def test_query_llm_connection_error():
    """Test handling of connection errors."""
    with patch("urllib.request.urlopen", side_effect=urllib.error.URLError("Connection refused")):
        keywords = query_llm_for_keywords("Bone Death")
        assert keywords == []

def test_query_llm_bad_json():
    """Test handling of bad JSON from LLM."""
    mock_response = MagicMock()
    mock_enter = MagicMock()
    mock_response.__enter__.return_value = mock_enter
    
    mock_read = MagicMock()
    mock_read.decode.return_value = json.dumps({
        "response": "invalid json {["
    })
    mock_enter.read.return_value = mock_read
    
    with patch("urllib.request.urlopen", return_value=mock_response):
        keywords = query_llm_for_keywords("Test Condition")
        assert keywords == []
