import os
import sys
import pytest
from unittest.mock import patch, MagicMock

from src.ingestion import RecordIngestionManager, identify_record_type


def test_identify_record_type():
    assert identify_record_type("some text with AHLTA WEB PRINT in it") == "AWP"
    assert identify_record_type("HAIMS scan result") == "HAIMS"
    assert identify_record_type("CERNER text content") == "JLV"
    assert identify_record_type("random other text") == "UNKNOWN"

@patch('doctr.io.DocumentFile')
@patch('doctr.models.ocr_predictor')
def test_extract_text_pdf_native(mock_ocr_predictor, mock_document_file):
    mock_fitz = MagicMock()
    mock_doc = MagicMock()
    mock_page = MagicMock()
    native_text = "This is native text " * 10
    mock_page.get_text.return_value = native_text
    mock_doc.__iter__.return_value = [mock_page]
    mock_fitz.open.return_value = mock_doc

    manager = RecordIngestionManager()
    
    with patch.dict('sys.modules', {'fitz': mock_fitz}), patch('os.path.isfile', return_value=True):
        raw_text = manager.extract_text("dummy.pdf")
        
    assert "[PAGE 1]" in raw_text
    assert native_text.strip() in raw_text

@patch('doctr.io.DocumentFile')
@patch('doctr.models.ocr_predictor')
def test_extract_text_pdf_ocr_fallback(mock_ocr_predictor, mock_document_file):
    mock_fitz = MagicMock()
    mock_doc = MagicMock()
    mock_page = MagicMock()
    mock_page.get_text.return_value = "       "
    
    mock_pixmap = MagicMock()
    mock_pixmap.tobytes.return_value = b"fake_png_data"
    mock_page.get_pixmap.return_value = mock_pixmap
    
    mock_doc.__iter__.return_value = [mock_page]
    mock_doc.__len__.return_value = 1
    mock_fitz.open.return_value = mock_doc

    mock_ocr = MagicMock()
    mock_ocr_predictor.return_value = mock_ocr
    
    mock_word1 = MagicMock(value="Hello")
    mock_word2 = MagicMock(value="DocTR")
    mock_line = MagicMock(words=[mock_word1, mock_word2])
    mock_block = MagicMock(lines=[mock_line])
    mock_page_result = MagicMock(blocks=[mock_block])
    mock_result = MagicMock(pages=[mock_page_result])
    mock_ocr.return_value = mock_result

    manager = RecordIngestionManager()
    
    with patch.dict('sys.modules', {'fitz': mock_fitz}), patch('os.path.isfile', return_value=True):
        raw_text = manager.extract_text("dummy_scanned.pdf")
        
    assert "[PAGE 1]" in raw_text
    assert "Hello DocTR" in raw_text
    
@patch('doctr.io.DocumentFile')
@patch('doctr.models.ocr_predictor')
def test_process_document(mock_ocr_predictor, mock_document_file):
    manager = RecordIngestionManager()
    
    with patch.object(manager, 'extract_text', return_value="AHLTA WEB PRINT ... some medical data") as mock_extract:
        raw_text, rec_type = manager.process_document("dummy.pdf")
        
        mock_extract.assert_called_once_with("dummy.pdf")
        assert "AHLTA WEB PRINT" in raw_text
        assert rec_type == "AWP"
