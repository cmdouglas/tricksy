"""Building ``TricksyStack`` for a test, with and without its Lambda bundle."""

from __future__ import annotations

import aws_cdk as cdk
import pytest

from stack import TricksyStack

#: ``TricksyStack`` reads these to build its SES identities and alerts subscription. Fake but
#: valid-looking, never anything real committed to this (public) repo.
_ENVIRONMENT = {
    "TRICKSY_SES_FROM_ADDRESS": "noreply@example.com",
    "TRICKSY_SES_DOGFOOD_RECIPIENTS": "player1@example.com,player2@example.com",
    "TRICKSY_OPERATOR_EMAIL": "operator@example.com",
    "TRICKSY_HOSTED_ZONE_ID": "Z0000000000EXAMPLE",
    "TRICKSY_WEB_DOMAIN": "play.example.com",
}

#: CDK's own switch naming the stacks whose assets get bundled. Empty means none, which leaves the
#: template the same but for the assets' hashes and needs no Docker.
WITHOUT_BUNDLING: dict[str, list[str]] = {"aws:cdk:bundling-stacks": []}


def build_stack(app: cdk.App, **environment: str) -> TricksyStack:
    with pytest.MonkeyPatch.context() as patch:
        for name, value in {**_ENVIRONMENT, **environment}.items():
            patch.setenv(name, value)
        return TricksyStack(app, "TricksyStack")
