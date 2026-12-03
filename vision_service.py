import io
import json
import re

from flask import current_app
from PIL import Image, ImageOps

from .chatbot_service import find_relevant_sites

ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png", "webp"}

PROMPT = """You are an expert on Indian cultural heritage. Look at the image and identify the \
monument, artwork, craft, dance form, costume, festival scene or cultural object shown.

Reply with JSON only, using exactly these keys:
{
  "identified": true or false,
  "name": "short name of what you identified, or empty if not identified",
  "category": "e.g. Historical Monument, Painting, Dance, Handicraft, Festival, Clothing",
  "location": "place or region in India if known, otherwise empty",
  "confidence": "high" or "medium" or "low",
  "explanation": "2 to 4 plain sentences about what it is and why it is significant, or what you see",
  "search_terms": ["up to 4 short keywords that would find this in a heritage database"]
}

Rules:
- If the image is not clearly related to Indian cultural heritage, set identified to false and \
briefly describe what you see in explanation.
- Never identify real people from their faces. If a person is the main subject, set identified to false.
- If you are not sure, use confidence "low". Do not invent facts."""


def prepare_image(file_storage):
    """Validates the upload and returns (jpeg_bytes). Raises ValueError for bad files."""
    filename = file_storage.filename or ""
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError("Please upload a JPG, PNG or WEBP image.")

    try:
        img = Image.open(file_storage.stream)
        img.verify()
        file_storage.stream.seek(0)
        img = Image.open(file_storage.stream)
        img = ImageOps.exif_transpose(img).convert("RGB")
    except Exception:
        raise ValueError("That file is not a valid image.")

    img.thumbnail((1024, 1024))            # smaller image = faster and cheaper
    buffer = io.BytesIO()
    img.save(buffer, format="JPEG", quality=85)
    return buffer.getvalue()


def _parse_json(text):
    text = (text or "").strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.MULTILINE).strip()
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("Unexpected response format")
    return data


def _clean(data):
    def s(key, limit):
        return str(data.get(key, "") or "").strip()[:limit]

    confidence = s("confidence", 10).lower()
    if confidence not in ("high", "medium", "low"):
        confidence = "low"

    terms = data.get("search_terms", [])
    terms = [str(t)[:40] for t in terms[:4]] if isinstance(terms, list) else []

    return {
        "identified": bool(data.get("identified")),
        "name": s("name", 120),
        "category": s("category", 80),
        "location": s("location", 120),
        "confidence": confidence,
        "explanation": s("explanation", 900),
        "search_terms": terms,
    }


def identify(file_storage):
    """Returns a dict describing the image plus matching library entries.
    Raises ValueError for bad uploads and RuntimeError if the AI is unavailable."""
    image_bytes = prepare_image(file_storage)

    api_key = current_app.config.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("Image identification needs the AI service, which is not configured.")

    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    models = [current_app.config["GEMINI_MODEL"]] + list(
        current_app.config.get("GEMINI_FALLBACK_MODELS", [])
    )

    result = None
    for model in models:
        try:
            response = client.models.generate_content(
                model=model,
                contents=[
                    types.Part.from_bytes(data=image_bytes, mime_type="image/jpeg"),
                    PROMPT,
                ],
                config=types.GenerateContentConfig(
                    temperature=0.2,
                    max_output_tokens=1024,
                    response_mime_type="application/json",
                ),
            )
            result = _clean(_parse_json(response.text))
            break
        except Exception as e:
            current_app.logger.warning("Vision model %s failed: %s", model, str(e)[:150])

    if result is None:
        raise RuntimeError("The AI service is busy right now. Please try again in a minute.")

    # Match against our own heritage library
    matches = []
    if result["identified"]:
        query = " ".join([result["name"], result["location"]] + result["search_terms"])
        matches = find_relevant_sites(query, limit=3)
    result["matches"] = matches
    return result