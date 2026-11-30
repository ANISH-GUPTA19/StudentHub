import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent / "services" / "studenthub-api"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

if os.getenv("VERCEL") and "ENVIRONMENT" not in os.environ:
    os.environ["ENVIRONMENT"] = "Production"

from app.main import app  # noqa: E402, F401
