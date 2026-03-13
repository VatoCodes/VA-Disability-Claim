"""
RecordIngestionManager — OCR extraction and military record-type detection.

Uses DocTR (Mindee) to extract text from scanned AWP, HAIMS, and JLV PDFs
and identifies the record type from header keywords.

Note: DocTR requires PyTorch as a backend. Both dependencies are loaded
lazily so the module is importable without them installed. The record-type
detection logic is intentionally separated from the OCR dependency so it
can be tested independently.
"""

import os


# ======================================================================
# Record-type detection (no heavy deps — always importable)
# ======================================================================

# Record-type keywords (checked against first ~1000 chars)
_TYPE_SIGNATURES = {
    "AWP": ["AHLTA WEB PRINT", "AWP"],
    "HAIMS": ["HAIMS", "RADIOGRAPH", "HEALTH ARTIFACT", "IMAGE MANAGEMENT"],
    "JLV": ["JOINT LONGITUDINAL VIEWER", "JLV", "VISTA", "CERNER"],
}


def identify_record_type(text_sample: str) -> str:
    """Classify a text snippet as AWP, HAIMS, JLV, or UNKNOWN."""
    upper = text_sample.upper()
    for rec_type, keywords in _TYPE_SIGNATURES.items():
        if any(kw in upper for kw in keywords):
            return rec_type
    return "UNKNOWN"
# ======================================================================
# RecordIngestionManager (requires doctr at runtime)
# ======================================================================

class RecordIngestionManager:
    """Traffic controller for military medical record ingestion."""

    def __init__(self, text_det_limit_side_len: int = 2500):
        """
        Args:
            text_det_limit_side_len: Previous PaddleOCR detection limit. 
                (Kept for signature compatibility but unused by DocTR)
        """
        # Lazy import so the module is importable without doctr installed
        from doctr.models import ocr_predictor

        # Initialize the DocTR predictor using pre-trained models
        self.ocr = ocr_predictor(pretrained=True)

    # ------------------------------------------------------------------
    # OCR extraction
    # ------------------------------------------------------------------
    def extract_text(self, file_path: str) -> str:
        """Extract text using PyMuPDF (native) and fallback to DocTR for scanned pages."""
        if not os.path.isfile(file_path):
            raise FileNotFoundError(f"Record not found: {file_path}")

        lines: list[str] = []
        is_pdf = file_path.lower().endswith('.pdf')
        
        if is_pdf:
            import fitz
            from doctr.io import DocumentFile

            doc = fitz.open(file_path)
            for i, page in enumerate(doc):
                page_num = i + 1
                lines.append(f"\n\n[PAGE {page_num}]\n\n")
                
                text = page.get_text().strip()
                if len(text) > 50:
                    lines.append(text)
                else:
                    # OCR fallback for this page
                    print(f"      OCR needed for page {page_num}/{len(doc)}")
                    # Render the page to a pixmap
                    pix = page.get_pixmap(dpi=150)
                    
                    # Pass the pixmap bytes directly to DocTR, avoiding disk I/O
                    img = DocumentFile.from_images([pix.tobytes("png")])
                    
                    # Run extraction
                    result = self.ocr(img)
                    
                    # Parse hierarhcical DocTR output: result -> pages -> blocks -> lines -> words
                    for p in result.pages:
                        for block in p.blocks:
                            for line in block.lines:
                                line_text = " ".join(word.value for word in line.words)
                                if line_text.strip():
                                    lines.append(line_text)
                                    
        else:
            # Handle direct image files
            from doctr.io import DocumentFile
            lines.append("\n\n[PAGE 1]\n\n")
            img = DocumentFile.from_images([file_path])
            result = self.ocr(img)
            
            for p in result.pages:
                for block in p.blocks:
                    for line in block.lines:
                        line_text = " ".join(word.value for word in line.words)
                        if line_text.strip():
                            lines.append(line_text)

        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Full pipeline step
    # ------------------------------------------------------------------
    def process_document(self, file_path: str) -> tuple[str, str]:
        """
        Ingest a scanned document:
        1. OCR extraction via DocTR
        2. Record-type detection from header text

        Returns:
            (raw_text, record_type)
        """
        raw_text = self.extract_text(file_path)
        rec_type = identify_record_type(raw_text[:1000])
        return raw_text, rec_type
