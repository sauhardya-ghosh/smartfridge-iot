"""Central configuration for SmartFridge."""
from pathlib import Path
import os

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

DATABASE_URL = os.getenv("SMARTFRIDGE_DATABASE_URL", f"sqlite:///{(DATA_DIR / 'smartfridge.db').as_posix()}")
DEVICE_API_KEY = os.getenv("SMARTFRIDGE_API_KEY", "").strip()
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "").strip()
WEIGHT_CHANGE_THRESHOLD_G = float(os.getenv("WEIGHT_CHANGE_THRESHOLD_G", "50"))
EXPIRY_WARNING_DAYS = int(os.getenv("EXPIRY_WARNING_DAYS", "3"))
TEMP_MIN_C = float(os.getenv("TEMP_MIN_C", "2.0"))
TEMP_MAX_C = float(os.getenv("TEMP_MAX_C", "8.0"))
APP_NAME = "SmartFridge"
APP_VERSION = "1.0.0"
