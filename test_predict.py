"""
Quick smoke test to inspect DocTR output structure on a raw PDF.
Run from project root: python test_predict.py
"""
from pprint import pprint
from doctr.models import ocr_predictor
from doctr.io import DocumentFile


def test():
    file_path = "data/raw/ROMERO_DREW AWP.pdf"
    print(f"Testing DocTR.predict on {file_path}")

    predictor = ocr_predictor(pretrained=True)
    doc = DocumentFile.from_pdf(file_path)
    result = predictor(doc)

    print(f"Number of pages: {len(result.pages)}")
    if result.pages:
        p0 = result.pages[0]
        print(f"First page — blocks: {len(p0.blocks)}")
        if p0.blocks:
            b0 = p0.blocks[0]
            print(f"  First block — lines: {len(b0.lines)}")
            if b0.lines:
                l0 = b0.lines[0]
                words = [w.value for w in l0.words]
                print(f"    First line words: {words}")


if __name__ == "__main__":
    test()
