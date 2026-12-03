import os
from dotenv import load_dotenv

load_dotenv()
url = os.getenv("CLOUDINARY_URL", "")

print("Starts with cloudinary://  :", url.startswith("cloudinary://"))
body = url.replace("cloudinary://", "", 1)
creds, _, cloud = body.partition("@")
key, _, secret = creds.partition(":")

print("Cloud name                 :", cloud)
print("API key is all digits      :", key.isdigit(), "| length:", len(key))
print("Secret length              :", len(secret))
print("Has < or > brackets        :", any(c in url for c in "<>"))
print("Has spaces or quotes       :", any(c in url for c in " \"'"))