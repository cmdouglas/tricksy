"""The notifier Lambda, its event source, DLQ and SES identities (ROADMAP.md 5.4)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from aws_cdk.assertions import Match, Template

#: The other Lambda function is the API function (ROADMAP.md 5.3), so these tests select the
#: notifier by its handler rather than assuming it's the only one.
_NOTIFIER_FUNCTION_PROPS = {
    "Properties": {"Handler": "tricksy.notifications.handler.lambda_handler"}
}


def _only_resource(template: Template, resource_type: str, props: Any = None) -> Mapping[str, Any]:
    resources = template.find_resources(resource_type, props)
    assert len(resources) == 1
    return next(iter(resources.values()))


def test_function_runtime_and_environment(template: Template) -> None:
    props = _only_resource(template, "AWS::Lambda::Function", _NOTIFIER_FUNCTION_PROPS)[
        "Properties"
    ]
    assert props["Runtime"] == "python3.13"
    assert props["Architectures"] == ["arm64"]
    env = props["Environment"]["Variables"]
    assert "TRICKSY_TABLE_NAME" in env
    assert env["TRICKSY_EMAIL_SENDER"] == "ses"
    assert "TRICKSY_SES_FROM_ADDRESS" in env


def test_function_has_dynamodb_read_write_policy(template: Template) -> None:
    template.has_resource_properties(
        "AWS::IAM::Policy",
        {
            "PolicyDocument": {
                "Statement": Match.array_with(
                    [
                        Match.object_like(
                            {
                                "Action": Match.array_with(
                                    ["dynamodb:GetItem", "dynamodb:PutItem"]
                                ),
                                "Effect": "Allow",
                            }
                        ),
                    ]
                ),
            },
        },
    )


def test_function_can_send_email(template: Template) -> None:
    template.has_resource_properties(
        "AWS::IAM::Policy",
        {
            "PolicyDocument": {
                "Statement": Match.array_with(
                    [
                        Match.object_like(
                            {
                                "Action": "ses:SendEmail",
                                "Effect": "Allow",
                            }
                        ),
                    ]
                ),
            },
        },
    )


def test_dlq_exists(template: Template) -> None:
    queues = template.find_resources("AWS::SQS::Queue")
    kept = [queue["Properties"].get("MessageRetentionPeriod") for queue in queues.values()]
    # The notifier's, the turn emails' and the bot runner's, beside the turn queue itself.
    assert sorted(kept, key=str) == [14 * 24 * 60 * 60] * 3 + [None]


def test_event_source_mapping(template: Template) -> None:
    ((name, function),) = template.find_resources(
        "AWS::Lambda::Function", _NOTIFIER_FUNCTION_PROPS
    ).items()
    assert function
    mapping = {"Properties": {"FunctionName": {"Ref": name}}}
    props = _only_resource(template, "AWS::Lambda::EventSourceMapping", mapping)["Properties"]
    assert props["BisectBatchOnFunctionError"] is True
    assert props["MaximumRetryAttempts"] == 3
    assert "OnFailure" in props["DestinationConfig"]
    # Absent altogether, not False - CDK only emits this key when report_batch_item_failures is
    # requested, and ROADMAP.md 5.4 deliberately doesn't ask for it.
    assert "FunctionResponseTypes" not in props


def test_ses_identities(template: Template) -> None:
    # The from-address's domain plus the two fake dogfood recipients the conftest fixture sets.
    identities = template.find_resources("AWS::SES::EmailIdentity")
    names = sorted(resource["Properties"]["EmailIdentity"] for resource in identities.values())
    assert names == ["example.com", "player1@example.com", "player2@example.com"]


def test_domain_identity_writes_its_dkim_records(template: Template) -> None:
    # Easy DKIM's three CNAMEs, written into the conftest fixture's hosted zone, are what verify
    # the domain with no confirmation click and sign every message sent from it.
    records = template.find_resources(
        "AWS::Route53::RecordSet",
        {"Properties": {"Type": "CNAME", "HostedZoneId": "Z0000000000EXAMPLE"}},
    )
    assert len(records) == 3


def test_send_permission_covers_sender_and_sandbox_recipients(template: Template) -> None:
    statements = [
        statement
        for policy in template.find_resources("AWS::IAM::Policy").values()
        for statement in policy["Properties"]["PolicyDocument"]["Statement"]
        if statement["Action"] == "ses:SendEmail"
    ]
    assert len(statements) == 3  # the API's, the notifier's and the turn emails'
    for statement in statements:
        # The domain identity plus one per dogfood recipient.
        assert len(statement["Resource"]) == 3
