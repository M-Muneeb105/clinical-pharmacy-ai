import pytesseract
from PIL import Image
import io

# Note for Windows Users: 
# Agar aapko "TesseractNotFoundError" aaye, toh aapko apne PC mein Tesseract-OCR install karna hoga.
# Phir uski path yahan set karni hogi, jaise:
pytesseract.pytesseract.tesseract_cmd = r'C:\Program Files\Tesseract-OCR\tesseract.exe'

def extract_text_from_image(image_bytes: bytes) -> str:
    """
    Takes image bytes, uses OCR to extract text, and returns the string.
    """
    try:
        # Convert bytes to PIL Image
        image = Image.open(io.BytesIO(image_bytes))
        
        # OCR Extraction
        extracted_text = pytesseract.image_to_string(image)
        
        # Basic cleaning (remove extra newlines)
        cleaned_text = "\n".join([line.strip() for line in extracted_text.splitlines() if line.strip()])
        
        return cleaned_text
        
    except Exception as e:
        print(f"OCR Extraction failed: {str(e)}")
        return ""