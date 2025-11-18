import os
from dotenv import load_dotenv

load_dotenv()

class Settings:
    entsoe_api_key: str = os.getenv("ENTSOE_API_KEY", "")
    entsoe_base_url: str = "https://web-api.tp.entsoe.eu/api"

settings = Settings()
