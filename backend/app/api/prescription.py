from fastapi import APIRouter, Depends, UploadFile, File, HTTPException
from sqlalchemy.orm import Session
import os
import base64
from google import genai
from google.genai import types
from openai import AsyncOpenAI  # Groq ke liye

from backend.app.db.session import get_db
from backend.app.api.dependencies import get_current_user
from backend.app.models.user import User
from backend.app.models.prescription import Prescription

router = APIRouter(
    prefix="/prescriptions",
    tags=["Prescription OCR"]
)

# --- Clients Initialize Karein ---
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GROQ_API_KEY = os.getenv("GROQ_API_KEY")

# Gemini Client
gemini_client = genai.Client(api_key=GEMINI_API_KEY)

# Groq Client (OpenAI compatible)
groq_client = AsyncOpenAI(
    api_key=GROQ_API_KEY, 
    base_url="https://api.groq.com/openai/v1"
) if GROQ_API_KEY else None


@router.post("/upload")
async def upload_prescription(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    # 1. Validate File Type
    if not file.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="Invalid file type. Please upload an image (JPG, PNG).")

    # 2. Read Image Bytes
    image_bytes = await file.read()
    mime_type = file.content_type

    # 3. Run OCR (Groq -> Gemini Fallback)
    extracted_text = ""
    last_error = "No vision models available."

    # ---------------------------------------------------------
    # ATTEMPT 1: GROQ VISION (Fastest)
    # ---------------------------------------------------------
    if groq_client:
        try:
            print("INFO: Trying Groq Vision for OCR...")
            # Image ko base64 mein encode karein (Groq ka format)
            base64_image = base64.b64encode(image_bytes).decode('utf-8')
            
            response = await groq_client.chat.completions.create(
                model="meta-llama/llama-4-scout-17b-16e-instruct", # Latest Groq vision model
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "text", 
                                "text": "Extract all the text from this medical prescription image accurately. Return ONLY the extracted text, nothing else. Do not add any extra commentary."
                            },
                            {
                                "type": "image_url",
                                "image_url": {
                                    "url": f"data:{mime_type};base64,{base64_image}"
                                }
                            }
                        ]
                    }
                ],
                temperature=0.1,
                timeout=15.0
            )
            
            extracted_text = response.choices[0].message.content.strip()
            print("SUCCESS: OCR successful using Groq Vision.")
            
        except Exception as e:
            print(f"WARNING: Groq Vision failed. Error: {str(e)}. Falling back to Gemini...")
            last_error = str(e)

    # ---------------------------------------------------------
    # ATTEMPT 2: GEMINI VISION (Fallback)
    # ---------------------------------------------------------
    if not extracted_text:
        try:
            print("INFO: Trying Gemini Vision for OCR...")
            # Image ko Gemini ke format mein convert karein
            image_part = types.Part.from_bytes(data=image_bytes, mime_type=mime_type)
            
            # Active vision models ki list
            vision_models = [
                "gemini-2.5-flash",
                "gemini-2.0-flash-001",
                "gemini-2.0-flash"
            ]

            for model_name in vision_models:
                try:
                    print(f"INFO: Trying Gemini Vision with model: {model_name}...")
                    response = await gemini_client.aio.models.generate_content(
                        model=model_name,
                        contents=[
                            "Extract all the text from this medical prescription image accurately. Return ONLY the extracted text, nothing else. Do not add any extra commentary.",
                            image_part
                        ]
                    )
                    
                    if response.text:
                        extracted_text = response.text.strip()
                        print(f"SUCCESS: OCR successful using Gemini ({model_name}).")
                        break # Success, exit loop
                        
                except Exception as e:
                    print(f"WARNING: Gemini model {model_name} failed. Error: {str(e)}")
                    last_error = str(e)
                    continue # Try next model

            # ---------------------------------------------------------
            # ATTEMPT 3: DYNAMIC DISCOVERY (Last Resort)
            # ---------------------------------------------------------
            if not extracted_text:
                print("INFO: Trying Dynamic Gemini Model Discovery...")
                available_models = []
                async for m in await gemini_client.aio.models.list():
                    if m.supported_actions and 'generateContent' in m.supported_actions:
                        available_models.append(m.name)
                
                for model_name in available_models:
                    try:
                        print(f"INFO: Trying dynamically discovered model: {model_name}...")
                        response = await gemini_client.aio.models.generate_content(
                            model=model_name,
                            contents=[
                                "Extract all the text from this medical prescription image accurately. Return ONLY the extracted text, nothing else. Do not add any extra commentary.",
                                image_part
                            ]
                        )
                        if response.text:
                            extracted_text = response.text.strip()
                            print(f"SUCCESS: OCR successful using dynamic model ({model_name}).")
                            break
                    except Exception:
                        continue

        except Exception as e:
            last_error = str(e)

    # 4. Check if extraction failed completely
    if not extracted_text:
        raise HTTPException(
            status_code=400, 
            detail=f"Could not extract text from image. Last error: {last_error}"
        )

    # 5. Save to Database
    new_prescription = Prescription(
        user_id=current_user.id,
        extracted_text=extracted_text,
        status="processed"
    )
    db.add(new_prescription)
    db.commit()
    db.refresh(new_prescription)

    # 6. Return Response (Including Privacy Warning)
    return {
        "message": "Prescription processed successfully.",
        "privacy_warning": "⚠️ Please ensure you have cropped or removed patient personal details (Name, MRN) before sharing. This data is processed locally.",
        "prescription_id": new_prescription.id,
        "extracted_text": extracted_text
    }