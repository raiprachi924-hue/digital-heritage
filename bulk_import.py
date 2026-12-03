"""
Bulk importer for Bharat Virasat.

What it does
  1. Adds the heritage entries in heritage_seed.json to your database
     (entries whose title already exists are skipped, so it is safe to re-run).
  2. Finds a photo for each entry on Wikipedia / Wikimedia Commons and keeps it ONLY if
     the file is under a Creative Commons licence or in the public domain.
     The photographer's name and the licence are saved in the image caption.
  3. Also adds photos to your original 8 entries (Taj Mahal, Hampi, ...) if they have none.
  4. Prints a report listing entries that still need a photo.

Usage (run from the project folder, with (venv) active):
  python bulk_import.py --limit 3        first, a small test
  python bulk_import.py                  everything
  python bulk_import.py --no-images      text only
  python bulk_import.py --only "Festivals"
"""
import argparse
import html
import io
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
SEED_FILE = os.path.join(HERE, "heritage_seed.json")

USER_AGENT = "BharatVirasatMiniProject/1.0 (college mini project; educational use)"
WIKI_SUMMARY = "https://en.wikipedia.org/api/rest_v1/page/summary/"
COMMONS_API = "https://commons.wikimedia.org/w/api.php"

MAX_BYTES = 5 * 1024 * 1024
FORMAT_TO_EXT = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}

# Your original 8 entries: title in your database -> Wikipedia article
EXISTING_ENTRIES = {
    "Taj Mahal": "Taj Mahal",
    "Hampi": "Hampi",
    "Konark Sun Temple": "Konark Sun Temple",
    "Khajuraho Group of Monuments": "Khajuraho Group of Monuments",
    "Bharatanatyam": "Bharatanatyam",
    "Madhubani Painting": "Madhubani art",
    "Diwali": "Diwali",
    "Pushkar Camel Fair": "Pushkar Camel Fair",
}

_cloud_ok = True  # switched off after the first cloud failure


# ------------------------------------------------------------------ network helpers
def http_get(url, timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return response.read()


def get_json(url):
    return json.loads(http_get(url).decode("utf-8"))


# ------------------------------------------------------------------ image lookup
def bigger_thumb(url, width):
    """Wikimedia thumbnail URLs contain '/320px-'. Ask for another width."""
    if width is None:
        return url
    return re.sub(r"/\d+px-", f"/{width}px-", url, count=1)


def commons_file_name(url):
    """Extracts the original file name from an upload.wikimedia.org URL."""
    parts = urllib.parse.urlparse(url).path.split("/")
    if "thumb" in parts:
        i = parts.index("thumb")
        name = parts[i + 3] if len(parts) > i + 3 else ""
    else:
        name = parts[-1]
    return urllib.parse.unquote(name)


def clean_html(text):
    text = re.sub(r"<[^>]+>", "", text or "")
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def caption_if_free(meta):
    """Returns a credit line if the licence is Creative Commons / public domain, else None."""
    lic = clean_html((meta.get("LicenseShortName") or {}).get("value", ""))
    if not lic or not lic.lower().startswith(("cc", "public domain", "pd")):
        return None
    artist = clean_html((meta.get("Artist") or {}).get("value", "")) or "Unknown author"
    return f"Photo: {artist[:90]} / Wikimedia Commons, {lic}"[:200]


def commons_metadata(file_name):
    params = urllib.parse.urlencode({
        "action": "query", "titles": "File:" + file_name,
        "prop": "imageinfo", "iiprop": "extmetadata", "format": "json",
    })
    data = get_json(COMMONS_API + "?" + params)
    for page in (data.get("query", {}).get("pages", {})).values():
        if "missing" in page:
            return None            # not on Commons (probably a non-free local file)
        info = page.get("imageinfo")
        if info:
            return info[0].get("extmetadata", {})
    return None


def wiki_lead_image(page_title):
    url = WIKI_SUMMARY + urllib.parse.quote(page_title.replace(" ", "_"), safe="")
    data = get_json(url)
    img = data.get("thumbnail") or data.get("originalimage")
    return img["source"] if img else None


def find_via_wikipedia(page_title):
    src = wiki_lead_image(page_title)
    if not src or src.lower().endswith((".svg", ".svg.png")):
        return None
    meta = commons_metadata(commons_file_name(src))
    if not meta:
        return None
    caption = caption_if_free(meta)
    return (src, caption) if caption else None


def find_via_commons_search(query):
    params = urllib.parse.urlencode({
        "action": "query", "generator": "search",
        "gsrsearch": query + " filetype:bitmap", "gsrnamespace": "6", "gsrlimit": "8",
        "prop": "imageinfo", "iiprop": "url|mime|size|extmetadata",
        "iiurlwidth": "960", "format": "json",
    })
    data = get_json(COMMONS_API + "?" + params)
    pages = sorted((data.get("query", {}).get("pages", {})).values(),
                   key=lambda p: p.get("index", 99))
    for page in pages:
        info = (page.get("imageinfo") or [{}])[0]
        if info.get("mime") not in ("image/jpeg", "image/png"):
            continue
        if info.get("width", 0) < 800:
            continue
        caption = caption_if_free(info.get("extmetadata", {}))
        if caption:
            return info.get("thumburl") or info.get("url"), caption
    return None


def find_image(wiki_title, title):
    """Returns (url, caption, how) or None."""
    for candidate in dict.fromkeys([wiki_title, title]):   # unique, keeps order
        if not candidate:
            continue
        try:
            found = find_via_wikipedia(candidate)
            if found:
                return found[0], found[1], "wikipedia"
        except Exception:
            pass
    try:
        found = find_via_commons_search(f"{title} India")
        if found:
            return found[0], found[1], "commons-search"
    except Exception:
        pass
    return None


def download_image(url):
    """Tries a few sizes. Returns (bytes, extension). Raises if nothing works."""
    last_error = None
    for width in (960, 640, None):
        try:
            data = http_get(bigger_thumb(url, width))
            if len(data) > MAX_BYTES:
                raise ValueError("image too large")
            img = Image.open(io.BytesIO(data))
            fmt = img.format
            img.verify()
            if fmt not in FORMAT_TO_EXT:
                raise ValueError("unsupported image format")
            return data, FORMAT_TO_EXT[fmt]
        except Exception as e:
            last_error = e
    raise last_error or ValueError("download failed")


# ------------------------------------------------------------------ storing images
def store_image(app, data, ext):
    """Saves to Cloudinary if it works, otherwise to app/static/uploads."""
    global _cloud_ok
    if _cloud_ok and os.getenv("CLOUDINARY_URL"):
        try:
            import cloudinary
            import cloudinary.uploader
            result = cloudinary.uploader.upload(
                io.BytesIO(data), folder="bharat_virasat", resource_type="image")
            return result["secure_url"]
        except Exception as e:
            _cloud_ok = False
            print("   (Cloudinary not available - using local storage instead:",
                  str(e)[:70].replace("\n", " "), ")")

    folder = os.path.join(app.static_folder, "uploads")
    os.makedirs(folder, exist_ok=True)
    name = f"{uuid.uuid4().hex}.{ext}"
    with open(os.path.join(folder, name), "wb") as f:
        f.write(data)
    return f"/static/uploads/{name}"


def fetch_and_store(app, wiki_title, title):
    """Full image pipeline for one entry. Returns (url, caption, how) or None."""
    found = find_image(wiki_title, title)
    if not found:
        return None
    src, caption, how = found
    try:
        data, ext = download_image(src)
    except Exception:
        return None
    return store_image(app, data, ext), caption, how


# ------------------------------------------------------------------ main program
def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    parser = argparse.ArgumentParser()
    parser.add_argument("--no-images", action="store_true", help="add text only")
    parser.add_argument("--limit", type=int, default=0, help="only process the first N new entries")
    parser.add_argument("--only", default="", help="only this category, e.g. Festivals")
    args = parser.parse_args()

    with open(SEED_FILE, encoding="utf-8") as f:
        entries = json.load(f)

    from app import create_app
    from app.extensions import db
    from app.models import Category, Site, SiteImage

    app = create_app()
    with app.app_context():
        categories = {c.name.lower(): c for c in Category.query.all()}
        existing_titles = {row[0].strip().lower() for row in db.session.query(Site.title).all()}

        added = skipped = images_added = 0
        no_image, auto_matched = [], []

        # ---------- 1. new entries
        processed = 0
        for e in entries:
            if args.only and e["category"].lower() != args.only.lower():
                continue
            if e["title"].strip().lower() in existing_titles:
                skipped += 1
                continue
            category = categories.get(e["category"].lower())
            if category is None:
                print(f"!! Category '{e['category']}' not found - skipping {e['title']}")
                continue
            if args.limit and processed >= args.limit:
                break
            processed += 1

            try:
                site = Site(
                    title=e["title"], category_id=category.category_id,
                    state=e["state"], city=e["city"], period=e["period"],
                    description=e["description"],
                    historical_background=e["historical_background"],
                    interesting_facts=e["interesting_facts"],
                    latitude=e.get("lat"), longitude=e.get("lon"),
                    is_featured=bool(e.get("featured")),
                )
                db.session.add(site)
                db.session.flush()

                got_image = False
                if not args.no_images:
                    result = fetch_and_store(app, e.get("wiki"), e["title"])
                    if result:
                        url, caption, how = result
                        db.session.add(SiteImage(site_id=site.site_id, image_url=url,
                                                 caption=caption, is_primary=True))
                        images_added += 1
                        got_image = True
                        if how != "wikipedia":
                            auto_matched.append(e["title"])
                    time.sleep(0.6)       # be polite to Wikimedia

                db.session.commit()
                added += 1
                existing_titles.add(e["title"].strip().lower())
                if not args.no_images and not got_image:
                    no_image.append(e["title"])
                print(f"[added] {e['title']:<34} image: {'yes' if got_image else 'NO'}")
            except Exception as err:
                db.session.rollback()
                print(f"!! Could not add {e['title']}: {str(err)[:100]}")

        # ---------- 2. photos for the original 8 entries
        if not args.no_images and not args.only:
            for title, wiki in EXISTING_ENTRIES.items():
                site = Site.query.filter(db.func.lower(Site.title) == title.lower()).first()
                if site is None or site.images:
                    continue
                try:
                    result = fetch_and_store(app, wiki, title)
                    if result:
                        url, caption, how = result
                        db.session.add(SiteImage(site_id=site.site_id, image_url=url,
                                                 caption=caption, is_primary=True))
                        db.session.commit()
                        images_added += 1
                        if how != "wikipedia":
                            auto_matched.append(title)
                        print(f"[photo] {title}")
                    else:
                        no_image.append(title)
                        print(f"[photo] {title}: no free photo found")
                    time.sleep(0.6)
                except Exception as err:
                    db.session.rollback()
                    print(f"!! Photo for {title} failed: {str(err)[:100]}")

        # ---------- report
        print("\n================ SUMMARY ================")
        print(f"New entries added      : {added}")
        print(f"Already existed        : {skipped}")
        print(f"Photos added           : {images_added}")
        if no_image:
            print("\nNeed a photo (add in Admin Panel -> Heritage Entries -> Edit):")
            for t in no_image:
                print("  -", t)
        if auto_matched:
            print("\nPhotos found by search - please CHECK these look right:")
            for t in auto_matched:
                print("  -", t)


if __name__ == "__main__":
    main()
