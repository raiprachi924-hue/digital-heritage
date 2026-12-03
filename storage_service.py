import io
import os
import re
import uuid

from flask import current_app, url_for
from PIL import Image

ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png", "webp"}
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}


def cloud_enabled():
    """Cloud storage is used whenever CLOUDINARY_URL is set in .env."""
    return bool(os.getenv("CLOUDINARY_URL"))


def _validate(file_storage):
    """Checks the file really is an allowed image. Returns its extension."""
    filename = file_storage.filename or ""
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError("Only JPG, PNG or WEBP images are allowed.")

    try:
        img = Image.open(file_storage.stream)
        img_format = img.format
        img.verify()
    except Exception:
        raise ValueError("That file is not a valid image.")

    if img_format not in ALLOWED_FORMATS:
        raise ValueError("Only JPG, PNG or WEBP images are allowed.")

    file_storage.stream.seek(0)
    return ext


def save_image(file_storage):
    """Validates and stores an uploaded image. Returns its public URL.
    Raises ValueError with a friendly message if something is wrong."""
    ext = _validate(file_storage)

    if cloud_enabled():
        import cloudinary
        import cloudinary.uploader

        data = file_storage.stream.read()
        try:
            result = cloudinary.uploader.upload(
                io.BytesIO(data),
                folder="bharat_virasat",
                resource_type="image",
            )
        except Exception as e:
            print("CLOUDINARY UPLOAD ERROR:", repr(e)[:300])
            current_app.logger.error("Cloudinary upload failed: %s", str(e)[:200])
            raise ValueError("Image upload to cloud storage failed. Please try again.")
        return result["secure_url"]

    # Local fallback (development without a Cloudinary key)
    new_name = f"{uuid.uuid4().hex}.{ext}"
    folder = os.path.join(current_app.static_folder, "uploads")
    os.makedirs(folder, exist_ok=True)
    file_storage.save(os.path.join(folder, new_name))
    return url_for("static", filename=f"uploads/{new_name}")


def delete_image(image_url):
    """Deletes a stored image, whether it lives in the cloud or locally."""
    if not image_url:
        return

    if "res.cloudinary.com" in image_url:
        match = re.search(r"/upload/(?:v\d+/)?(.+)\.[A-Za-z0-9]+$", image_url)
        if match and cloud_enabled():
            import cloudinary
            import cloudinary.uploader
            try:
                cloudinary.uploader.destroy(match.group(1), resource_type="image")
            except Exception as e:
                current_app.logger.warning("Cloudinary delete failed: %s", str(e)[:200])
        return

    if "/static/uploads/" in image_url:
        name = os.path.basename(image_url)
        path = os.path.join(current_app.static_folder, "uploads", name)
        if os.path.isfile(path):
            os.remove(path)