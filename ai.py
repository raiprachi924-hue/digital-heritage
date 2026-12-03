import time

from flask import Blueprint, render_template, request, jsonify, url_for
from flask_login import current_user

from ..extensions import db
from ..models import ChatHistory
from ..services import chatbot_service, vision_service

ai_bp = Blueprint("ai", __name__)

MAX_MESSAGE_LENGTH = 500
_recent_requests = {}


def is_rate_limited(key, limit=12, window=60):
    """Allows at most `limit` messages per `window` seconds for one user or IP."""
    now = time.time()
    hits = [t for t in _recent_requests.get(key, []) if now - t < window]
    if len(hits) >= limit:
        _recent_requests[key] = hits
        return True
    hits.append(now)
    _recent_requests[key] = hits
    return False


def clean_history(raw):
    """Keeps only the last few well-formed turns sent by the browser."""
    cleaned = []
    if not isinstance(raw, list):
        return cleaned
    for item in raw[-6:]:
        if not isinstance(item, dict):
            continue
        role = item.get("role")
        text = item.get("text")
        if role in ("user", "bot") and isinstance(text, str) and text.strip():
            cleaned.append({"role": role, "text": text.strip()[:1000]})
    return cleaned


@ai_bp.route("/chatbot")
def chatbot():
    return render_template("ai/chatbot.html")


@ai_bp.route("/api/chat", methods=["POST"])
def chat():
    data = request.get_json(silent=True) or {}
    message = str(data.get("message", "")).strip()

    if not message:
        return jsonify(error="Please type a question."), 400
    if len(message) > MAX_MESSAGE_LENGTH:
        return jsonify(error=f"Please keep your question under {MAX_MESSAGE_LENGTH} characters."), 400

    limiter_key = f"u{current_user.user_id}" if current_user.is_authenticated else request.remote_addr
    if is_rate_limited(limiter_key):
        return jsonify(error="You are asking too quickly. Please wait a moment."), 429

    reply, source = chatbot_service.get_reply(message, clean_history(data.get("history")))

    try:
        db.session.add(ChatHistory(
            user_id=current_user.user_id if current_user.is_authenticated else None,
            user_message=message,
            bot_response=reply,
        ))
        db.session.commit()
    except Exception:
        db.session.rollback()   # a failed save should never break the chat

    return jsonify(reply=reply, source=source)
  
  


@ai_bp.route("/identify")
def identify():
    return render_template("ai/identify.html")


@ai_bp.route("/api/identify", methods=["POST"])
def identify_api():
    upload = request.files.get("image")
    if not upload or not upload.filename:
        return jsonify(error="Please choose an image first."), 400

    limiter_key = "id-" + (f"u{current_user.user_id}" if current_user.is_authenticated else request.remote_addr)
    if is_rate_limited(limiter_key, limit=5, window=60):
        return jsonify(error="Too many requests. Please wait a minute."), 429

    try:
        result = vision_service.identify(upload)
    except ValueError as e:                 # bad file
        return jsonify(error=str(e)), 400
    except RuntimeError as e:               # AI unavailable
        return jsonify(error=str(e)), 503

    result["matches"] = [
        {
            "title": s.title,
            "location": f"{s.city}, {s.state}",
            "url": url_for("heritage.detail", site_id=s.site_id),
        }
        for s in result["matches"]
    ]
    return jsonify(result)