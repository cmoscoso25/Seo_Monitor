import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

SITES = [
    "https://asesoriasisapres.com",
    "https://idsdigital.cl",
]

USER_AGENT = "IDS Digital SEO Monitor/1.0 (+https://idsdigital.cl/seo-monitor)"

MAX_PAGES = int(os.getenv("MAX_PAGES", "100"))
MAX_DEPTH = int(os.getenv("MAX_DEPTH", "4"))
REQUEST_DELAY = float(os.getenv("REQUEST_DELAY", "1.5"))
REQUEST_TIMEOUT = int(os.getenv("REQUEST_TIMEOUT", "15"))
SLOW_PAGE_THRESHOLD = float(os.getenv("SLOW_PAGE_THRESHOLD", "3.0"))

BASE_DIR = Path(__file__).parent
OUTPUT_DIR = BASE_DIR / "reports"
OUTPUT_DIR.mkdir(exist_ok=True)

GSC_CREDENTIALS_PATH = os.getenv("GSC_CREDENTIALS_PATH", str(BASE_DIR / "credentials.json"))
GSC_TOKEN_PATH = os.getenv("GSC_TOKEN_PATH", str(BASE_DIR / "token.json"))

TITLE_MIN_LEN = 30
TITLE_MAX_LEN = 65
DESCRIPTION_MIN_LEN = 70
DESCRIPTION_MAX_LEN = 160
CONTENT_MIN_WORDS = 300
