from dotenv import load_dotenv
load_dotenv()

import cloudinary
import cloudinary.api

print("Cloud name:", cloudinary.config().cloud_name)
try:
    print("Connection:", cloudinary.api.ping())
except Exception as e:
    print("FAILED:", e)