"""Reads settings from environment variables (.env file in development)."""
import os

from dotenv import load_dotenv

load_dotenv()

RIOT_API_KEY = os.getenv("RIOT_API_KEY", "")
RIOT_PLATFORM = os.getenv("RIOT_PLATFORM", "tr1")
RIOT_REGION = os.getenv("RIOT_REGION", "europe")
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://riot:riot@localhost:5432/riot")
