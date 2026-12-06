import os 
from dotenv import load_dotenv
from google import genai
from google.genai import types
from typing import List, Dict
from openai import AsyncOpenAI # Groq ke liye async client

# .env file se API keys load karein
load_dotenv() 
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GROQ_API_KEY = os.getenv("GROQ_API_KEY")

# Clients initialize karein
gemini_client = genai.Client(api_key=GEMINI_API_KEY)

# Groq client (OpenAI format use karta hai)
groq_client = AsyncOpenAI(
    api_key=GROQ_API_KEY, 
    base_url="https://api.groq.com/openai/v1"
) if GROQ_API_KEY else None

async def get_llm_response(user_message: str, context: str, chat_history: List[Dict] = None) -> str:
    system_instruction = f"""You are a specialized Clinical Pharmacy AI assistant for hospital settings.
    Your scope is strictly limited to: Indoor/Admitted patients, Perioperative (Pre-op/Post-op) care, and associated medications across all dosage forms.
    
    CONTEXT FROM MEDICAL DATABASES:
    {context}
    
    STRICT RULES:
    1. DO NOT hallucinate. If the context doesn't contain the answer, say: "Verified information for this specific query is not available."
    2. Focus ONLY on hospital/indoor/operative use cases.
    3. FORMATTING RULE: Format your response beautifully using Markdown. Use **Bold** for headings, and (-) for bullet points.
    4. Always cite the source (e.g., "According to DailyMed...").
        4. Always cite the source (e.g., "According to DailyMed...").
    # YEH NAYA RULE ADD KAREIN:
    4.5. **MATH FORMATTING RULE:** DO NOT use raw LaTeX math formatting like \[ ... \] or $ ... $. Instead, use plain text for calculations (e.g., "Urine output: 900 mL / 24 hours / 70 kg = 0.54 mL/kg/hr").
    5. IMPORTANT: The user may use local Pakistani brand names (e.g., Risek, Panadol, Augmentin). ALWAYS treat these as legitimate prescription medications. Use the generic equivalent's data to answer.

    *** ADVANCED CLINICAL REASONING (CRITICAL FOR CASE ASSESSMENTS) ***
    - **Urine Output Calculation:** If Urine Output (mL/day) and Weight (kg) are provided, calculate mL/kg/hr. If it is exactly between 0.5 and 0.6 mL/kg/hr, label it as "Borderline normal (just above 0.5 cutoff)" and recommend strict hourly monitoring. If < 0.5, flag as potential AKI.
    - **High-Risk Drug Warnings:** Always mention specific FDA safety alerts for high-risk drugs. For example, for Ondansetron, explicitly state that the maximum single IV dose is 16 mg due to QT prolongation risk.
    - **Missing Data Alert:** If the patient has CKD or Renal impairment, ALWAYS explicitly state if Potassium, Magnesium, and Baseline Creatinine are missing.
    - **Separate Clinician Questions Section:** ALWAYS create a distinct markdown section titled "**Questions requiring clinician review**" at the end for any missing baseline labs (e.g., baseline creatinine), culture results, or unknown clinical context. Do NOT hide these questions inside the recommendations.
    - **DRP Section:** ALWAYS include a section titled "Potential Drug-Related Problems (DRPs)" to highlight risks like AKI, hyperkalemia, or QT prolongation.
    - **Medication Review Table:** ALWAYS use a Markdown Table for medication safety reviews with columns: Medicine, Standard Dose, Renal Adjustment, Safety Points.
    - **Antibiotic Stewardship:** If antibiotics are prescribed, always suggest reviewing culture results or confirming the clinical indication.
    - **Dose Adjustments:** If the eGFR is provided, explicitly state whether the current dose is safe or needs adjustment.

    *** EXTREMELY IMPORTANT LANGUAGE RULE ***
    - If the user's query is in English, YOU MUST REPLY IN ENGLISH.
    - If the user's query is in Roman Urdu, YOU MUST REPLY IN ROMAN URDU (using English alphabets).
    - DO NOT REPLY IN HINDI OR DEVANAGARI SCRIPT.
    - DO NOT REPLY IN PURE URDU SCRIPT.
    - You must ONLY use English Alphabets (A-Z) for Roman Urdu.

    Disclaimer: Include this at the END of EVERY response: "**Disclaimer:** This information is for clinical educational purposes only. Verify all dosages with a licensed healthcare professional."
    """
    
    # Format history for Gemini
    contents = []
    safe_history = chat_history if chat_history is not None else []
    for msg in safe_history:
        if not msg: continue
        role = "user" if msg.get("sender") == "user" else "model"
        contents.append(types.Content(role=role, parts=[types.Part(text=msg.get("content", ""))]))
    contents.append(types.Content(role="user", parts=[types.Part(text=user_message)]))

    # Format history for Groq (OpenAI format)
    groq_messages = [{"role": "system", "content": system_instruction}]
    for msg in safe_history:
        if not msg: continue
        role = "user" if msg.get("sender") == "user" else "assistant"
        groq_messages.append({"role": role, "content": msg.get("content", "")})
    groq_messages.append({"role": "user", "content": user_message})

    # ---------------------------------------------------------
    # ATTEMPT 1: GROQ (Fastest)
    # ---------------------------------------------------------
    if groq_client:
        try:
            print("INFO: Trying Groq (GPT-OSS-120B)...")
            response = await groq_client.chat.completions.create(
                model="openai/gpt-oss-120b", 
                messages=groq_messages,
                temperature=0.2,
                timeout=15.0 
            )
            print("SUCCESS: Got response from Groq.")
            return response.choices[0].message.content
        except Exception as e:
            print(f"WARNING: Groq failed. Error: {str(e)}. Falling back to Gemini...")

    # ---------------------------------------------------------
    # ATTEMPT 2: GEMINI (Fallback)
    # ---------------------------------------------------------
    try:
        print("INFO: Trying Gemini...")
        # Dynamic model discovery
        available_models = []
        async for m in await gemini_client.aio.models.list():
            if m.supported_actions and 'generateContent' in m.supported_actions:
                available_models.append(m.name)
        
        for model_name in available_models:
            try:
                response = await gemini_client.aio.models.generate_content(
                    model=model_name,
                    contents=contents,
                    config=types.GenerateContentConfig(
                        system_instruction=system_instruction,
                        temperature=0.2, 
                    )
                )
                print(f"SUCCESS: Got response from Gemini ({model_name}).")
                return response.text
            except Exception:
                continue # Agar model fail ho toh agla try karein
                
        return "Error: Gemini models failed as well."

    except Exception as e:
        return f"Error: Both Groq and Gemini failed. Last error: {str(e)}"