"""Settings, read from environment variables.

For local runs, put them in server/.env (git ignores it). On Render they are set in the
service's Environment tab. Never commit real values.
"""

import os
from pathlib import Path


def _load_dotenv() -> None:
    """Reads KEY=VALUE lines from server/.env without overriding real environment variables."""
    path = Path(__file__).resolve().parent.parent / ".env"
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv()

# Postgres connection string from Neon, e.g. postgresql://user:pass@host/db?sslmode=require.
# A sqlite:/// URL also works, for trying the server without Neon.
DATABASE_URL = os.environ.get("DATABASE_URL", "")

# The Google Apps Script web app that emails codes (apps-script/send-code.gs).
# Empty turns sending off: every request for a code then fails with CodeNotSent.
EMAIL_SENDER_URL = os.environ.get("EMAIL_SENDER_URL", "")

# The shared secret the Apps Script checks (its SENDER_SECRET script property), so only
# this server can send emails through it. Keep it out of git, like the URL.
EMAIL_SENDER_SECRET = os.environ.get("EMAIL_SENDER_SECRET", "")

# How long a sign-in lasts before the app has to sign in again.
SESSION_HOURS = int(os.environ.get("SESSION_HOURS", "12"))

# Set to 1 behind a proxy that adds the caller's address to X-Forwarded-For (Render).
TRUST_PROXY = os.environ.get("TRUST_PROXY", "") == "1"

# Largest request body accepted, in bytes. Every real request is far smaller.
MAX_BODY_BYTES = 64 * 1024
