import os
from dotenv import load_dotenv
from google import genai

load_dotenv()
client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

candidates = [
    "gemini-3.5-flash",
    "gemini-2.5-flash",
    "gemini-3.5-flash-lite",
    "gemini-2.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-3.6-flash",
]

working = []
for model in candidates:
    try:
        reply = client.models.generate_content(
            model=model, contents="In one short sentence, who built the Taj Mahal?"
        )
        print(f"OK     {model}: {reply.text.strip()[:80]}")
        working.append(model)
    except Exception as e:
        print(f"FAILED {model}: {str(e)[:90]}")

print("\nWorking models:", working)