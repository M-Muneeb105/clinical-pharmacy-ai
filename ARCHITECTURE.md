# 🏗️ System Architecture - Clinical Pharmacy AI

This document outlines the technical architecture, database schema, and data flow of the Clinical Pharmacy AI system.

## 1. High-Level Architecture

The system follows a modern **Client-Server architecture** with a decoupled frontend and a robust backend API.

*   **Frontend (Client):** Built with HTML/JS/Tailwind CSS. It handles UI rendering, user interactions, local state management (JWT token), and role-based UI adjustments.
*   **Backend (Server):** Built with Python/FastAPI. It acts as the orchestrator, handling authentication, database queries, RAG retrieval, OCR processing, and LLM communication.
*   **Database (PostgreSQL):** Stores relational data (Users, Chats) and vector embeddings (for RAG) using the `pgvector` extension.
*   **External AI Services:** 
    *   **Groq API:** Primary LLM and Vision model for ultra-fast responses.
    *   **Google Gemini API:** Fallback LLM and Vision model for reliability.

## 2. Tech Stack Breakdown

| Layer | Technology |
| :--- | :--- |
| **Frontend** | HTML5, Tailwind CSS, Vanilla JavaScript, FontAwesome, Marked.js |
| **Backend** | Python 3.12+, FastAPI, Uvicorn |
| **Database** | PostgreSQL, SQLAlchemy (ORM), pgvector |
| **Authentication** | JWT (JSON Web Tokens), Passlib (Argon2 hashing) |
| **AI/LLM** | `openai` SDK (for Groq), `google-genai` SDK (for Gemini) |
| **OCR** | Groq Vision (Primary), Gemini Vision (Fallback) |

## 3. Database Schema (Core Entities)

The database is designed to handle multi-role users, chat histories, and prescription records.

*   **`roles` Table:** Defines system roles (Doctor, Pharmacist, Pharm-D Student, Nurse).
*   **`users` Table:** Stores user credentials, `role_id` (Foreign Key), and profile info.
*   **`conversations` Table:** Stores chat sessions (id, user_id, title, updated_at).
*   **`messages` Table:** Stores individual messages (id, conversation_id, sender, content).
*   **`prescriptions` Table:** Stores OCR extracted text and user_id.
*   *(Implicit) `clinical_documents` Table:* Stores medical texts and `vector` embeddings for RAG.

## 4. Core Data Flows

### A. Retrieval-Augmented Generation (RAG) Flow
1.  User sends a query via Frontend.
2.  Backend receives the query and scans it for local Pakistani brands (DRAP Mapping).
3.  The query (and mapped generic terms) is converted into a vector embedding.
4.  `pgvector` performs a similarity search in the database to retrieve relevant clinical context.
5.  The context + User query + System Prompt are sent to the LLM (Groq/Gemini).
6.  LLM generates a medically safe, context-aware response.

### B. Smart OCR Flow (Prescription Upload)
1.  User uploads an image.
2.  Backend validates the file and reads bytes.
3.  **Groq Vision** is called first to extract text. 
4.  If Groq fails, the system falls back to **Gemini Vision** (Trying multiple models).
5.  Extracted text is returned to the frontend and displayed in an **Editable Text Area** for user correction.
6.  Upon user confirmation, the text is analyzed by the LLM.

### C. LLM Multi-Provider Fallback
To ensure high availability and speed:
1.  System attempts to connect to **Groq** (Llama 3.3) due to its high speed.
2.  If Groq fails (timeout, rate limit, API error), it automatically falls back to **Gemini** (using dynamic model discovery).

## 5. Security & Role-Based Access Control (RBAC)

*   **Authentication:** All API endpoints (except login/register) require a valid JWT Bearer token.
*   **Role Enforcement:** The backend checks the user's role via the `/auth/me` endpoint. The frontend dynamically hides/shows buttons (Case Solver, Upload Rx) based on this role.
*   **Clinical Safety:** The system prompt contains strict instructions to prevent hallucinations and enforce medical disclaimers.