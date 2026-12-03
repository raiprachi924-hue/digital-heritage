import os
import pymysql
from dotenv import load_dotenv

load_dotenv()

conn = pymysql.connect(
    host=os.getenv("DB_HOST"),
    port=int(os.getenv("DB_PORT")),
    user=os.getenv("DB_USER"),
    password=os.getenv("DB_PASSWORD"),
    charset="utf8mb4",
)

with open("database/schema.sql", "r", encoding="utf-8") as f:
    script = f.read()

statements = [s.strip() for s in script.split(";") if s.strip()]

try:
    with conn.cursor() as cur:
        for stmt in statements:
            cur.execute(stmt)
    conn.commit()
    print("Database and tables created successfully.")

    with conn.cursor() as cur:
        cur.execute("USE heritage_platform_db")
        for table in ["Users", "HeritageCategories", "HeritageSites",
                      "HeritageImages", "UserContributions", "Favorites", "ChatHistory"]:
            cur.execute(f"SELECT COUNT(*) FROM {table}")
            print(f"{table}: {cur.fetchone()[0]} rows")
except Exception as e:
    print("Error:", e)
finally:
    conn.close()