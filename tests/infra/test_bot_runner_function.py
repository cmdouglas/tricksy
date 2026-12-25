"""The bot runner Lambda and what it is allowed to touch (ROADMAP.md 6.7)."""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

import pytest
from aws_cdk.assertions import Template

_HANDLER = "tricksy.runner.handler.lambda_handler"


@pytest.fixture
def function(template: Template) -> tuple[str, Mapping[str, Any]]:
    ((name, resource),) = template.find_resources(
        "AWS::Lambda::Function", {"Properties": {"Handler": _HANDLER}}
    ).items()
    return name, resource["Properties"]


def test_it_knows_the_table_and_the_api(function: tuple[str, Mapping[str, Any]]) -> None:
    variables = function[1]["Environment"]["Variables"]
    assert set(variables) == {"TRICKSY_TABLE_NAME", "TRICKSY_API_URL"}


def test_it_wakes_only_when_a_turn_starts(
    template: Template, function: tuple[str, Mapping[str, Any]]
) -> None:
    (mapping,) = template.find_resources(
        "AWS::Lambda::EventSourceMapping", {"Properties": {"FunctionName": {"Ref": function[0]}}}
    ).values()
    (only,) = mapping["Properties"]["FilterCriteria"]["Filters"]
    assert json.loads(only["Pattern"]) == {
        "dynamodb": {
            "OldImage": {"is_my_turn": {"BOOL": [False]}},
            "NewImage": {"is_my_turn": {"BOOL": [True]}},
        }
    }
    assert "OnFailure" in mapping["Properties"]["DestinationConfig"]


def test_it_may_touch_accounts_but_no_game(
    template: Template, function: tuple[str, Mapping[str, Any]]
) -> None:
    role = function[1]["Role"]["Fn::GetAtt"][0]
    (policy,) = template.find_resources(
        "AWS::IAM::Policy", {"Properties": {"Roles": [{"Ref": role}]}}
    ).values()
    on_items = [
        statement
        for statement in policy["Properties"]["PolicyDocument"]["Statement"]
        if "dynamodb:GetItem" in statement["Action"]
    ]
    (statement,) = on_items
    keys = statement["Condition"]["ForAllValues:StringLike"]["dynamodb:LeadingKeys"]
    assert keys == ["PLAYER#*", "TOKEN#*"]
    assert "dynamodb:Scan" not in statement["Action"]
