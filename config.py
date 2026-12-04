"""Paths and local settings. Owner: Noman Akhtar."""
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads")
INSTANCE_FOLDER = os.path.join(BASE_DIR, "instance")
DATABASE_PATH = os.path.join(INSTANCE_FOLDER, "bijlisamajh.db")
MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB
SECRET_KEY = os.environ.get("SECRET_KEY", "dev-only-change-me")  # local demo only
