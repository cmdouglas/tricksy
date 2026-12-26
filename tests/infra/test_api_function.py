"""The API Lambda function and the HTTP API in front of it (ROADMAP.md 5.3)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from aws_cdk.assertions import Match, Template


def _only_resource(template: Template, resource_type: str, props: Any = None) -> Mapping[str, Any]:
    resources = template.find_resources(resource_type, props)
    assert len(resources) == 1
    return next(iter(resources.values()))


#: Two Lambda functions exist since ROADMAP.md 5.4 (the notifier is the other one), so these
#: tests select the API function by its handler rather than assuming it's the only one.
_API_FUNCTION_PROPS = {"Properties": {"Handler": "tricksy.api.lambda_handler.handler"}}


def test_function_runtime_and_architecture(template: Template) -> None:
    props = _only_resource(template, "AWS::Lambda::Function", _API_FUNCTION_PROPS)["Properties"]
    assert props["Runtime"] == "python3.13"
    assert props["Architectures"] == ["arm64"]
    assert props["Handler"] == "tricksy.api.lambda_handler.handler"
    # The default of 128 comes with too little CPU to check a password quickly.
    assert props["MemorySize"] == 1024


def test_function_environment(template: Template) -> None:
    props = _only_resource(template, "AWS::Lambda::Function", _API_FUNCTION_PROPS)["Properties"]
    env = props["Environment"]["Variables"]
    assert "TRICKSY_TABLE_NAME" in env
    assert "TRICKSY_DYNAMODB_ENDPOINT" not in env
    # Without this, verification and password reset emails would go to the log.
    assert env["TRICKSY_EMAIL_SENDER"] == "ses"
    assert env["TRICKSY_SES_FROM_ADDRESS"]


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


def test_http_api_exists(template: Template) -> None:
    props = _only_resource(template, "AWS::ApiGatewayV2::Api")["Properties"]
    assert props["ProtocolType"] == "HTTP"


def test_http_api_has_default_route(template: Template) -> None:
    routes = template.find_resources("AWS::ApiGatewayV2::Route")
    assert len(routes) == 1
    route = next(iter(routes.values()))
    assert route["Properties"]["RouteKey"] == "$default"


def test_no_api_keys(template: Template) -> None:
    assert template.find_resources("AWS::ApiGateway::ApiKey") == {}
    assert template.find_resources("AWS::ApiGateway::UsagePlan") == {}


def test_outputs_the_api_url(template: Template) -> None:
    http_api_id = next(iter(template.find_resources("AWS::ApiGatewayV2::Api")))
    template.has_output("*", {"Value": {"Fn::GetAtt": [http_api_id, "ApiEndpoint"]}})
