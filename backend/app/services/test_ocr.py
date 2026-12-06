from PIL import Image, ImageDraw, ImageFont
import io
from backend.app.services.ocr import extract_text_from_image

def run_test():
    print("Generating dummy prescription image...")
    # Create a blank white image
    img = Image.new('RGB', (600, 200), color = (255, 255, 255))
    d = ImageDraw.Draw(img)
    
    # Add text to image
    text = "Rx:\n1. Panadol 500mg - 1 tab TID\n2. Augmentin 625mg - 1 tab BID"
    d.text((20,20), text, fill=(0,0,0))
    
    # Save image to bytes
    img_byte_arr = io.BytesIO()
    img.save(img_byte_arr, format='PNG')
    image_bytes = img_byte_arr.getvalue()
    
    print("Running OCR extraction...")
    extracted_text = extract_text_from_image(image_bytes)
    
    print("\n--- Extracted Text ---")
    print(extracted_text)
    print("----------------------")
    
    if "Panadol" in extracted_text or "Augmentin" in extracted_text:
        print("SUCCESS: OCR is working perfectly!")
    else:
        print("WARNING: OCR might not be working correctly. Please check Tesseract installation.")

if __name__ == "__main__":
    run_test()