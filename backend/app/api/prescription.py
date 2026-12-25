import asyncio
import base64
import mimetypes
import os
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from google import genai
from google.genai import types
from openai import AsyncOpenAI
from sqlalchemy.orm import Session

from backend.app.api.dependencies import get_current_user
from backend.app.db.session import get_db
from backend.app.models.prescription import Prescription
from backend.app.models.user import User

router = APIRouter(
    prefix="/prescriptions",
    tags=["Prescription OCR"]
)

OCR_PROMPT = (
    "Extract all the text from this medical prescription image accurately. "
    "Return ONLY the extracted text, nothing else. Do not add any extra commentary."
)

MAX_IMAGE_BYTES = 10 * 1024 * 1024  # 10 MB limit for cloud memory/timeout safety
DEFAULT_GROQ_VISION_MODEL = ""  # Optional: only runs if GROQ_VISION_MODEL is explicitly set
DEFAULT_GEMINI_VISION_MODELS = [
    "gemini-3.5-flash-lite",
    "gemini-3.8-flash",
    "gemini-flash-lite-latest",
]

_gemini_client: Optional[genai.Client] = None
_groq_client: Optional[AsyncOpenAI] = None


def _get_gemini_client() -> Optional[genai.Client]:
    global _gemini_client
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        return None
    if _gemini_client is None:
        _gemini_client = genai.Client(api_key=api_key)
    return _gemini_client


def _get_groq_client() -> Optional[AsyncOpenAI]:
    global _groq_client
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        return None
    if _groq_client is None:
        _groq_client = AsyncOpenAI(
            api_key=api_key,
            base_url="https://api.groq.com/openai/v1",
        )
    return _groq_client


def _resolve_image_mime_type(file: UploadFile) -> str:
    mime_type = (file.content_type or "").lower().strip()
    if mime_type == "image/jpg":
        return "image/jpeg"
    if mime_type.startswith("image/"):
        return mime_type

    # Fallback: guess MIME type from filename if client omitted content_type
    guessed, _ = mimetypes.guess_type(file.filename or "")
    if guessed and guessed.lower().startswith("image/"):
        guessed_lower = guessed.lower()
        return "image/jpeg" if guessed_lower == "image/jpg" else guessed_lower

    return ""


def _short_error(err: Exception) -> str:
    return str(err).replace("\n", " ").strip()[:250]


@router.post("/upload")
async def upload_prescription(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        # 1. Safely Validate File Type
        mime_type = _resolve_image_mime_type(file)
        if not mime_type:
            raise HTTPException(
                status_code=400,
                detail="Invalid file type. Please upload an image (JPG, PNG, WEBP).",
            )

        # 2. Read & Validate Image Bytes
        image_bytes = await file.read()
        if not image_bytes:
            raise HTTPException(status_code=400, detail="Uploaded image file is empty.")
        if len(image_bytes) > MAX_IMAGE_BYTES:
            raise HTTPException(
                status_code=400,
                detail="Image is too large (max 10 MB). Please upload a smaller or cropped image.",
            )

        # 3. Run OCR (Optional Groq -> Gemini Fallback) with strict per-call timeouts
        extracted_text = ""
        provider_used = None
        errors = []

        # ATTEMPT 1: GROQ VISION (Optional — skipped unless GROQ_VISION_MODEL is explicitly set)
        groq_model = os.getenv("GROQ_VISION_MODEL", DEFAULT_GROQ_VISION_MODEL).strip()
        if groq_model:
            groq_client = _get_groq_client()
            if groq_client:
                try:
                    print(f"INFO: Trying Groq Vision ({groq_model}) for OCR...")
                    base64_image = base64.b64encode(image_bytes).decode("utf-8")

                    response = await groq_client.chat.completions.create(
                        model=groq_model,
                        messages=[
                            {
                                "role": "user",
                                "content": [
                                    {"type": "text", "text": OCR_PROMPT},
                                    {
                                        "type": "image_url",
                                        "image_url": {
                                            "url": f"data:{mime_type};base64,{base64_image}"
                                        },
                                    },
                                ],
                            }
                        ],
                        temperature=0.1,
                        timeout=15.0,
                    )

                    raw_content = response.choices[0].message.content if response.choices else None
                    if isinstance(raw_content, str) and raw_content.strip():
                        extracted_text = raw_content.strip()
                        provider_used = f"groq:{groq_model}"
                        print(f"SUCCESS: OCR successful using Groq Vision ({groq_model}).")
                    else:
                        errors.append(f"Groq ({groq_model}): Empty response")
                except Exception as e:
                    print(f"WARNING: Groq Vision failed: {e}")
                    errors.append(f"Groq ({groq_model}): {_short_error(e)}")
            else:
                errors.append("Groq: GROQ_API_KEY is missing")
        else:
            print("INFO: Skipping Groq Vision (GROQ_VISION_MODEL not configured).")

        # ATTEMPT 2: GEMINI VISION (Active Defaults + Fallback)
        if not extracted_text:
            gemini_client = _get_gemini_client()
            if gemini_client:
                env_gemini_model = os.getenv("GEMINI_VISION_MODEL", "").strip()
                if env_gemini_model:
                    vision_models = [env_gemini_model] + [
                        m for m in DEFAULT_GEMINI_VISION_MODELS if m != env_gemini_model
                    ]
                else:
                    vision_models = list(DEFAULT_GEMINI_VISION_MODELS)

                image_part = types.Part.from_bytes(data=image_bytes, mime_type=mime_type)

                for model_name in vision_models:
                    try:
                        print(f"INFO: Trying Gemini Vision ({model_name}) for OCR...")
                        response = await asyncio.wait_for(
                            gemini_client.aio.models.generate_content(
                                model=model_name,
                                contents=[OCR_PROMPT, image_part],
                            ),
                            timeout=15.0,
                        )
                        text_value = (getattr(response, "text", None) or "").strip()
                        if text_value:
                            extracted_text = text_value
                            provider_used = f"gemini:{model_name}"
                            print(f"SUCCESS: OCR successful using Gemini ({model_name}).")
                            break
                        errors.append(f"Gemini ({model_name}): Empty response")
                    except asyncio.TimeoutError:
                        print(f"WARNING: Gemini Vision ({model_name}) timed out.")
                        errors.append(f"Gemini ({model_name}): Timed out after 15s")
                    except Exception as e:
                        print(f"WARNING: Gemini model {model_name} failed: {e}")
                        errors.append(f"Gemini ({model_name}): {_short_error(e)}")
            else:
                errors.append("Gemini: GEMINI_API_KEY is missing")

        # 4. If all OCR attempts failed, return combined diagnostics as JSON
        if not extracted_text:
            error_summary = " | ".join(errors) if errors else "No vision models available."
            raise HTTPException(
                status_code=502,
                detail=f"Could not extract text from image. {error_summary}",
            )

        # 5. Save to Database safely
        try:
            new_prescription = Prescription(
                user_id=current_user.id,
                extracted_text=extracted_text,
                status="processed",
            )
            db.add(new_prescription)
            db.commit()
            db.refresh(new_prescription)
        except Exception as db_error:
            db.rollback()
            raise HTTPException(
                status_code=500,
                detail=f"OCR succeeded, but failed to save to database: {_short_error(db_error)}",
            )

        # 6. Return Response
        return {
            "message": "Prescription processed successfully.",
            "privacy_warning": (
                "Please ensure you have cropped or removed patient personal details "
                "(Name, MRN) before uploading. Prescription images are processed via "
                "configured cloud AI vision services."
            ),
            "prescription_id": new_prescription.id,
            "extracted_text": extracted_text,
            "provider_used": provider_used,
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Unexpected OCR error: {_short_error(e)}",
        )