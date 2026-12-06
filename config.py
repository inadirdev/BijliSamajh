"""Paths and local settings. Owner: Noman Akhtar."""
import os
import secrets

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_FOLDER = os.environ.get("UPLOAD_FOLDER", os.path.join(BASE_DIR, "uploads"))
INSTANCE_FOLDER = os.path.join(BASE_DIR, "instance")
DATABASE_PATH = os.environ.get("DATABASE_PATH", os.path.join(INSTANCE_FOLDER, "bijlisamajh.db"))
MAX_UPLOAD_BYTES = int(os.environ.get("MAX_UPLOAD_BYTES", 10 * 1024 * 1024))  # 10 MB
SECRET_KEY = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
DEBUG = os.environ.get("FLASK_DEBUG", "").lower() in {"1", "true", "yes"}
DATABASE_MONITOR_ADMINS = tuple(
    email.strip().casefold()
    for email in os.environ.get("DATABASE_MONITOR_ADMINS", "").split(",")
    if email.strip()
)
