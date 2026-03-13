import fitz  # PyMuPDF
import sys

def analyze_pdf(file_path):
    print(f"Analyzing {file_path}...")
    try:
        doc = fitz.open(file_path)
        num_pages = len(doc)
        print(f"Total Pages: {num_pages}")
        
        # Check first 5 pages for text
        text_length = 0
        for i in range(min(5, num_pages)):
            page = doc[i]
            text = page.get_text()
            text_length += len(text.strip())
            
        print(f"Text chars extracted from first {min(5, num_pages)} pages: {text_length}")
        
    except Exception as e:
        print(f"Error reading PDF: {e}")

if __name__ == "__main__":
    analyze_pdf("data/raw/ROMERO_DREW AWP.pdf")
    analyze_pdf("data/raw/ROMERO_DREW HAIMS.pdf")
    analyze_pdf("data/raw/ROMERO_DREW_JLV.pdf")
