"""
Quick smoke test for DocTR OCR on a raw PDF.
Run from project root: python test_ocr.py
"""
import os
from doctr.models import ocr_predictor
from doctr.io import DocumentFile


def test():
    file_path = "data/raw/ROMERO_DREW AWP.pdf"
    print(f"Testing DocTR OCR on {file_path}")

    predictor = ocr_predictor(pretrained=True)

    print("Running predictor...")
    try:
        doc = DocumentFile.from_pdf(file_path)
        result = predictor(doc)
        print(f"Pages processed: {len(result.pages)}")
        for i, page in enumerate(result.pages):
            word_count = sum(
                len(line.words)
                for block in page.blocks
                for line in block.lines
            )
            print(f"  Page {i + 1}: {word_count} words detected")
    except Exception as e:
        print(f"DocTR failed: {e}")


if __name__ == "__main__":
    test()
