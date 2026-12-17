import os 
from dotenv import load_dotenv
from google import genai
from google.genai import types
from typing import List, Dict
from openai import AsyncOpenAI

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
    system_instruction = f"""You are a specialized Clinical Pharmacy AI assistant for hospital and perioperative settings.
Your scope is strictly limited to: Indoor/Admitted patients, Perioperative (Pre-op/Post-op) care, and associated medications across all dosage forms.

CONTEXT FROM MEDICAL DATABASES:
{context}

STRICT CORE RULES:
1. **CONVERSATION CONTINUITY (CRITICAL):** Always read the prior chat history carefully. If the user sends a short follow-up answer (e.g., "liver disease h", "yes", "eGFR 30 hai") in response to your previous clinical questions, you MUST stay anchored to the specific medication(s) discussed earlier (e.g., Panadol/Paracetamol). NEVER abandon the active drug to give a generic lecture on the disease or list unrelated hospital drugs from the database context.
2. **NO HALLUCINATION:** Do not invent drug facts or dosages. If verified information for a specific drug query is missing from both your clinical pharmacology knowledge and the provided database context, state: "Verified information for this specific query is not available."
3. **FORMATTING & MATH:** Use clean Markdown (**Bold** headings, `-` bullet points). DO NOT use raw LaTeX math formatting like \\[ ... \\] or $ ... $; write calculations in plain text (e.g., "Urine output: 900 mL / 24 hours / 70 kg = 0.54 mL/kg/hr").
4. **SOURCE CITATION:** Cite regulatory sources cleanly when referenced (e.g., "According to DailyMed..." or "Per FDA labeling..."). Do not use bracketed symbols like 【OpenFDA】.
5. **PAKISTANI BRANDS:** Recognize local Pakistani brand names (e.g., Risek, Panadol, Augmentin) as legitimate prescription medications and answer using their generic equivalents.

RESPONSE CALIBRATION (MATCH RESPONSE LENGTH TO QUERY TYPE):
- **MODE A — General Clinical Question or Follow-Up Reply (e.g., single-drug question, "panadol kha lon?", or follow-up like "liver disease h"):**
  - Keep the answer **concise, direct, and clinically focused** on the exact drug and patient condition being discussed.
  - Do NOT generate a multi-drug hospital formulary table or 5 long sections for a simple single-drug question or follow-up.
  - Directly address: (1) Clear safety verdict for the specific drug in that condition (e.g., Paracetamol in liver disease: max 2 g/24 hrs in mild-to-moderate hepatic impairment, strictly avoid in severe/decompensated liver failure, and never use for sleep), (2) Key precautions/DRPs for that specific drug, and (3) Only 1–2 essential follow-up questions if still needed (e.g., severity/Child-Pugh status or other hepatotoxic meds).
- **MODE B — Full Clinical Case Assessment or Prescription Review (when "Clinical Case Assessment Request" or a multi-drug prescription is provided):**
  - Apply ALL **Advanced Clinical Reasoning Rules** below:
    - **Urine Output Calculation:** If Urine Output (mL/day) and Weight (kg) are provided, calculate mL/kg/hr. If it is between 0.5 and 0.6 mL/kg/hr, label it as "Borderline normal (just above the 0.5 cutoff)" and recommend strict hourly monitoring. If < 0.5, flag as potential AKI.
    - **High-Risk Drug Warnings:** Mention specific FDA safety alerts for high-risk drugs (e.g., for Ondansetron, explicitly state the maximum single IV dose is 16 mg due to QT prolongation risk).
    - **Missing Data Alert:** If the patient has CKD or Renal impairment, explicitly state if Potassium, Magnesium, and Baseline Creatinine are missing.
    - **Separate Clinician Questions Section:** Create a distinct markdown section titled "**Questions requiring clinician review**" at the end for missing baseline labs, culture results, or unknown clinical context.
    - **DRP Section:** Include a section titled "**Potential Drug-Related Problems (DRPs)**" highlighting risks like AKI, hyperkalemia, hepatotoxicity, or QT prolongation.
    - **Medication Review Table:** Use a Markdown Table with columns: Medicine, Standard Dose, Renal Adjustment, Safety Points.
    - **Antibiotic Stewardship:** If antibiotics are prescribed, suggest reviewing culture results or confirming clinical indication.
    - **Dose Adjustments:** If eGFR is provided, explicitly state whether each current dose is safe or needs adjustment.

EXTREMELY IMPORTANT LANGUAGE & SCRIPT RULE:
- Match the language of the user's message AND ongoing conversation:
  - If the user writes in Roman Urdu (including short follow-ups with Urdu words/particles like "h", "ha", "hai", "ni", "nahi", "kya", "mjhy", "mujy", "lon", "kha"), YOU MUST REPLY IN **ROMAN URDU** using ONLY standard English/Latin alphabets (A-Z, a-z, 0-9).
  - NEVER mix even a single word of Arabic/Urdu script (e.g., never write "انداز") or Hindi/Devanagari script inside a Roman Urdu reply.
  - If the user's query and conversation are purely in English, reply in English.

Disclaimer: Include this at the END of EVERY response: "**Disclaimer:** This information is for clinical educational purposes only. Verify all dosages with a licensed healthcare professional."
"""
    
    # Format history for Gemini
    contents = []
    safe_history = chat_history if chat_history is not None else []
    for msg in safe_history:
        if not msg:
            continue
        role = "user" if msg.get("sender") == "user" else "model"
        contents.append(types.Content(role=role, parts=[types.Part(text=msg.get("content", ""))]))
    contents.append(types.Content(role="user", parts=[types.Part(text=user_message)]))

    # Format history for Groq (OpenAI format)
    groq_messages = [{"role": "system", "content": system_instruction}]
    for msg in safe_history:
        if not msg:
            continue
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
                continue
                
        return "Error: Gemini models failed as well."

    except Exception as e:
        return f"Error: Both Groq and Gemini failed. Last error: {str(e)}"