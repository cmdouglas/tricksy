"""The queue a turn waits in, and the Lambda that emails it (ROADMAP.md 8.1)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import pytest
from aws_cdk.assertions import Template

from tricksy.notifications.turn_queue import DELAY_SECONDS

_HANDLER = "tricksy.notifications.turn_emails.lambda_handler"


@pytest.fixture
def function(template: Template) -> tuple[str, Mapping[str, Any]]:
    ((name, resource),) = template.find_resources(
        "AWS::Lambda::Function", {"Properties": {"Handler": _HANDLER}}
    ).items()
    return name, resource["Properties"]


def test_the_queue_holds_a_turn_as_long_as_a_local_run_does(
    template: Template, function: tuple[str, Mapping[str, Any]]
) -> None:
    ((name, queue),) = template.find_resources(
        "AWS::SQS::Queue", {"Properties": {"DelaySeconds": DELAY_SECONDS}}
    ).items()
    assert "deadLetterTargetArn" in queue["Properties"]["RedrivePolicy"]

    (mapping,) = template.find_resources(
        "AWS::Lambda::EventSourceMapping", {"Properties": {"FunctionName": {"Ref": function[0]}}}
    ).values()
    assert mapping["Properties"]["EventSourceArn"] == {"Fn::GetAtt": [name, "Arn"]}

    (notifier,) = template.find_resources(
        "AWS::Lambda::Function",
        {"Properties": {"Handler": "tricksy.notifications.handler.lambda_handler"}},
    ).values()
    variables = notifier["Properties"]["Environment"]["Variables"]
    assert variables["TRICKSY_TURN_EMAIL_QUEUE_URL"] == {"Ref": name}


def test_it_sends_real_mail_and_reads_no_game(
    template: Template, function: tuple[str, Mapping[str, Any]]
) -> None:
    assert function[1]["Environment"]["Variables"]["TRICKSY_EMAIL_SENDER"] == "ses"
    role = function[1]["Role"]["Fn::GetAtt"][0]
    (policy,) = template.find_resources(
        "AWS::IAM::Policy", {"Properties": {"Roles": [{"Ref": role}]}}
    ).values()
    (on_items,) = [
        statement
        for statement in policy["Properties"]["PolicyDocument"]["Statement"]
        if "dynamodb:GetItem" in statement["Action"]
    ]
    assert on_items["Condition"] == {
        "ForAllValues:StringLike": {"dynamodb:LeadingKeys": ["PLAYER#*"]}
    }
