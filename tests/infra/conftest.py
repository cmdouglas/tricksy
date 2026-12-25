"""Shared fixtures for ``tests/infra/`` (ROADMAP.md 5.1-5.5)."""

from __future__ import annotations

import aws_cdk as cdk
import pytest
from aws_cdk.assertions import Template

from ._helpers import WITHOUT_BUNDLING, build_stack


@pytest.fixture(scope="session")
def template() -> Template:
    """The synthesized CloudFormation template. Building the Lambda bundle is skipped, since nothing
    in a template depends on what is inside it: that is ``test_bundle.py``'s job, and skipping it is
    what lets every other test here run without Docker."""
    return Template.from_stack(build_stack(cdk.App(context=WITHOUT_BUNDLING)))
