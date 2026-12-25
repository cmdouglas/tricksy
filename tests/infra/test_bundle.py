"""The Lambda deployment package itself (ROADMAP.md 5.3). The only test here that bundles, and so
the only one that needs Docker: the rest of ``tests/infra/`` reads the template, which does not
depend on what is in the package."""

from __future__ import annotations

import subprocess
from pathlib import Path

import aws_cdk as cdk
import pytest
from aws_cdk.aws_lambda import Runtime

from ._helpers import build_stack

pytestmark = pytest.mark.integration


def test_every_handler_imports_from_the_bundle_alone(tmp_path: Path) -> None:
    """Run inside Lambda's own runtime image, with no network and nothing on the path but the
    bundle: a missing dependency, or a compiled wheel for the wrong platform, fails here rather than
    on the first request after a deploy."""
    app = cdk.App(outdir=str(tmp_path))
    build_stack(app)
    app.synth()

    # The functions share one package, so there is exactly one with our source in it.
    (bundle,) = (path.parent for path in tmp_path.glob("asset.*/tricksy"))
    assert not (bundle / "httpx2").exists(), "the cli extra leaked into the bundle"
    assert not (bundle / "aws_cdk").exists(), "the infra extra leaked into the bundle"

    result = subprocess.run(
        [
            *("docker", "run", "--rm", "--network", "none"),
            *("--volume", f"{bundle}:/var/task:ro", "--workdir", "/var/task"),
            *("--entrypoint", "python", Runtime.PYTHON_3_13.bundling_image.image),
            "-c",
            "from tricksy.api.lambda_handler import handler\n"
            "from tricksy.notifications.handler import lambda_handler as notifier\n"
            "from tricksy.notifications.turn_emails import lambda_handler as turn_emails\n"
            "from tricksy.runner.handler import lambda_handler as runner\n"
            "assert all(map(callable, (handler, notifier, turn_emails, runner)))",
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
