#!/usr/bin/env python3
"""CDK entry point, run only via ``cdk synth``/``cdk deploy`` (ROADMAP.md 5.1, DESIGN.md §14).

Never imported by tests, which construct ``TricksyStack`` directly
(``tests/infra/test_table_parity.py``) - this module calls ``app.synth()`` at import time, which
a test importing it would trigger as a side effect.

The region is pinned because CloudFront takes its certificate from ``us-east-1`` alone, and one
stack in one region is simpler than a second stack for the certificate. The account is whichever one
the operator's credentials are for.
"""

from __future__ import annotations

import aws_cdk as cdk

from stack import TricksyStack

app = cdk.App()
TricksyStack(app, "TricksyStack", env=cdk.Environment(region="us-east-1"))
app.synth()
