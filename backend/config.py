import os
from pathlib import Path
BASE_DIR = Path(__file__).resolve().parents[1]
# Minimal .env reader using only Python's standard library.
env_file = BASE_DIR / ".env"
if env_file.exists():
    for raw in env_file.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))

DATABASE_PATH = os.getenv("EMP_DATABASE", str(BASE_DIR / "instance" / "emp.sqlite3"))
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
SECRET_KEY = os.getenv("SECRET_KEY", "change-this-development-secret-before-deployment")
ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "admin@emp.local")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "Admin@123")
ADMIN_NAME = os.getenv("ADMIN_NAME", "System Administrator")
MAIL_FROM = os.getenv("MAIL_FROM", "noreply@emp.local")
SMTP_HOST = os.getenv("SMTP_HOST", "")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
