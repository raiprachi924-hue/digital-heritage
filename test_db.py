import os
import pymysql
from dotenv import load_dotenv

load_dotenv()

try:
    conn = pymysql.connect(
        host=os.getenv("DB_HOST"),
        port=int(os.getenv("DB_PORT")),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
    )
    with conn.cursor() as cur:
        cur.execute("SELECT VERSION()")
        print("Connected! MySQL version:", cur.fetchone()[0])
    conn.close()
except Exception as e:
    print("Connection failed:", e)