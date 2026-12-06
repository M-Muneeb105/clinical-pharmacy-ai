import os
from google import genai

# API Key check
api_key = os.getenv("GEMINI_API_KEY")
if not api_key:
    print("❌ ERROR: GEMINI_API_KEY environment variable set nahi hai!")
    print("Terminal mein chalayein: $env:GEMINI_API_KEY='aapki_key'")
    exit()

print(f"✅ API Key mil gayi (Shuru ke 10 characters): {api_key[:10]}...")

try:
    client = genai.Client(api_key=api_key)
    print("⏳ Gemini se baat kar rahe hain...")
    
    response = client.models.generate_content(
        model="gemini-1.5-flash",
        contents="Say 'Hello, I am working!' in one line."
    )
    
    print(f"✅ SUCCESS! Gemini ka jawab: {response.text}")
    print("🎉 Aapki API key bilkul theek kaam kar rahi hai!")
    
except Exception as e:
    print(f"❌ ERROR: Gemini API se connect nahi ho saka")
    print(f"Details: {str(e)}")