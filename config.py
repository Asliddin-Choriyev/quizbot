import os
from pathlib import Path
from dotenv import load_dotenv

# Base paths
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
IMPORTS_DIR = BASE_DIR / "imports"
EXPORTS_DIR = BASE_DIR / "exports"
TEMPLATES_DIR = BASE_DIR / "templates"
BACKUP_DIR = DATA_DIR / "backups"

# Ensure runtime directories exist
for p in [DATA_DIR, IMPORTS_DIR, EXPORTS_DIR, TEMPLATES_DIR, BACKUP_DIR]:
    p.mkdir(parents=True, exist_ok=True)

# Load .env file
load_dotenv(BASE_DIR / ".env")

# Bot credentials & configuration
BOT_TOKEN = (os.getenv("BOT_TOKEN") or os.getenv("TELEGRAM_BOT_TOKEN") or "").strip()

# Admin IDs: always include primary co-admins, plus any additional comma-separated IDs
ADMIN_IDS: list[int] = [5606522749, 6250947707]
admin_ids_raw = os.getenv("ADMIN_IDS", "").strip()
if admin_ids_raw:
    for uid in admin_ids_raw.split(","):
        uid = uid.strip()
        if uid.isdigit():
            uid_int = int(uid)
            if uid_int not in ADMIN_IDS:
                ADMIN_IDS.append(uid_int)

# Database settings
DB_PATH = Path(os.getenv("DB_PATH", str(DATA_DIR / "quizbot.db")))

# Default preferences
DEFAULT_LANGUAGE = os.getenv("DEFAULT_LANGUAGE", "uz").strip().lower()
DEFAULT_TIMER = int(os.getenv("DEFAULT_TIMER", "30"))
MAX_IMPORT_ROWS = int(os.getenv("MAX_IMPORT_ROWS", "50000"))
MAX_FILE_SIZE_MB = int(os.getenv("MAX_FILE_SIZE_MB", "50"))

def is_admin(user_id: int) -> bool:
    """Check if a telegram user ID has administrator privileges."""
    return user_id in ADMIN_IDS

# Allowed User IDs: only admins and these whitelisted Telegram IDs can access the bot
ALLOWED_USER_IDS: set[int] = set()
allowed_users_raw = os.getenv("ALLOWED_USER_IDS", "").strip()
if allowed_users_raw:
    for uid in allowed_users_raw.split(","):
        uid = uid.strip()
        if uid.isdigit():
            ALLOWED_USER_IDS.add(int(uid))

def is_allowed_user(user_id: int | None) -> bool:
    """Check if a telegram user ID is permitted to enter and use the private bot."""
    if not user_id:
        return False
    return (user_id in ADMIN_IDS) or (user_id in ALLOWED_USER_IDS)
