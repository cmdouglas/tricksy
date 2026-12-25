"""Random strings that people will type into a command."""

from __future__ import annotations

import secrets


def typeable_token(nbytes: int) -> str:
    """``secrets.token_urlsafe``, but never starting with ``-``.

    About one result in 64 would, and ``argparse`` then takes ``tricksy rules show -abc...`` for an
    option and stops with a usage error. Drawing again costs a small fraction of a bit.
    """
    token = secrets.token_urlsafe(nbytes)
    while token.startswith("-"):
        token = secrets.token_urlsafe(nbytes)
    return token
