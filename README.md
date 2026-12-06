# 🏥 Clinical Pharmacy AI Assistant

A medically safe, research-ready Clinical Pharmacy AI designed specifically for Pakistani hospitals. This system assists healthcare professionals with indoor, perioperative (Pre-op/Post-op), and post-operative medication queries, utilizing local DRAP brand mappings and Retrieval-Augmented Generation (RAG).

## 🚀 Key Features

*   **Hybrid RAG Pipeline:** Combines PostgreSQL (`pgvector`) for local clinical context and external LLMs for advanced reasoning.
*   **Local Brand Mapping:** Intelligently understands Pakistani brand names (e.g., Risek, Panadol, Augmentin) and maps them to generic equivalents (Omeprazole, Paracetamol, Co-amoxiclav).
*   **Clinical Case Solver:** A specialized form to input patient demographics, renal function (eGFR), and post-op medications to generate structured Medication Safety Reviews.
*   **Smart OCR:** Uses Groq Vision and Gemini Vision (fallback) to accurately extract text from handwritten and printed prescriptions (replacing Tesseract).
*   **Role-Based Access Control (RBAC):** 
    *   *Doctor:* Case Solver + Chat.
    *   *Pharmacist:* OCR + Chat + Case Solver.
    *   *Pharm-D Student:* Full Access.
    *   *Nurse:* Chat only (Dosage verification & interaction checking).
*   **Multi-Provider LLM Fallback:** Uses Groq (Llama 3.3) for ultra-fast responses, falling back to Google Gemini models if Groq fails.
*   **Strict Clinical Safety:** Hardcoded system prompts to prevent hallucinations, enforce medical disclaimers, and require clinician review for missing labs (like Potassium/Magnesium).

## 🛠️ Tech Stack

*   **Frontend:** HTML5, Tailwind CSS, Vanilla JavaScript, FontAwesome.
*   **Backend:** Python, FastAPI, Uvicorn.
*   **Database:** PostgreSQL, `pgvector` (for embeddings), SQLAlchemy.
*   **AI & LLMs:** Google Gemini API, Groq API (Llama 3).
*   **OCR:** Gemini Vision & Groq Vision.
*   **Authentication:** JWT (JSON Web Tokens), Passlib (Argon2).

## ⚙️ Installation & Setup

### Prerequisites
*   Python 3.10+
*   PostgreSQL (with `pgvector` extension installed)
*   API Keys: Google Gemini, Groq

### 1. Clone the Repository
```bash
git clone https://github.com/m.muneeb/clinical-pharmacy-ai.git
cd clinical-pharmacy-ai