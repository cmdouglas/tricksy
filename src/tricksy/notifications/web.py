"""Where the web client is, for emails that link to it (DESIGN.md §11.2)."""

from __future__ import annotations

import os

#: The site's own address, such as ``https://play.example.com``. Unset means there is no site.
WEB_URL_ENV = "TRICKSY_WEB_URL"


def web_url() -> str | None:
    """Only ever from the environment. The address a request says it came to is the sender's to
    choose, and a password reset email built from it would hand the token to whoever that is."""
    return os.environ.get(WEB_URL_ENV, "").rstrip("/") or None
