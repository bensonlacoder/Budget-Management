"""Sends emailed codes through the team's Google Apps Script web app
(apps-script/send-code.gs). Before, the desktop app called the script itself; now only
the server does."""

import logging
from typing import Callable, Optional

import httpx

from . import config

log = logging.getLogger(__name__)

# (email, code, purpose) -> True once the email was handed to the sender.
SendFunction = Callable[[str, str, str], bool]

_sender: Optional[SendFunction] = None


def set_sender(sender: Optional[SendFunction]) -> None:
    """Replaces the sender, for tests. None restores the real one."""
    global _sender
    _sender = sender


def _send_with_apps_script(email: str, code: str, purpose: str) -> bool:
    url = config.EMAIL_SENDER_URL
    if not url.startswith("https://"):
        log.warning("Email sending is off: EMAIL_SENDER_URL is not set to an https URL")
        return False
    try:
        # Apps Script answers through a redirect to googleusercontent.com.
        body = {"email": email, "code": code, "purpose": purpose}
        if config.EMAIL_SENDER_SECRET:
            body["secret"] = config.EMAIL_SENDER_SECRET
        reply = httpx.post(url, json=body, follow_redirects=True, timeout=15.0)
        ok = reply.status_code == 200 and reply.json().get("ok") is True
    except (httpx.HTTPError, ValueError):
        ok = False
    if not ok:
        # Never log the code itself.
        log.warning("The email sender did not confirm a %s code", purpose)
    return ok


def send(email: str, code: str, purpose: str) -> bool:
    return (_sender or _send_with_apps_script)(email, code, purpose)
