"""The website's bucket and distribution (ROADMAP.md 8.7). ``web/nginx.conf`` serves the same site
in Compose, where the browser tests run. What they prove holds on AWS only while the two agree."""

from __future__ import annotations

import json
import re
import subprocess
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import aws_cdk as cdk
import pytest
from aws_cdk.assertions import Match, Template

from ._helpers import WITHOUT_BUNDLING, build_stack

_ROOT = Path(__file__).resolve().parents[2]
_NGINX = (_ROOT / "web" / "nginx.conf").read_text()


@pytest.fixture(scope="module")
def distribution(template: Template) -> Mapping[str, Any]:
    (resource,) = template.find_resources("AWS::CloudFront::Distribution").values()
    config: Mapping[str, Any] = resource["Properties"]["DistributionConfig"]
    return config


def _headers(template: Template, behavior: Mapping[str, Any]) -> dict[str, str]:
    """What a behavior adds to each response, by lower-case name."""
    policy = template.to_json()["Resources"][behavior["ResponseHeadersPolicyId"]["Ref"]]
    config = policy["Properties"]["ResponseHeadersPolicyConfig"]
    security = config["SecurityHeadersConfig"]
    assert security["ContentTypeOptions"]["Override"]
    custom = config.get("CustomHeadersConfig", {"Items": []})["Items"]
    return {
        "content-security-policy": security["ContentSecurityPolicy"]["ContentSecurityPolicy"],
        "referrer-policy": security["ReferrerPolicy"]["ReferrerPolicy"],
        "x-content-type-options": "nosniff",
        **{item["Header"].lower(): item["Value"] for item in custom},
    }


def test_headers_are_the_ones_nginx_sends(
    template: Template, distribution: Mapping[str, Any]
) -> None:
    always = {
        name.lower(): value.strip('"')
        for name, value in re.findall(r'add_header (\S+) (".*"|\S+) always;', _NGINX)
    }
    assert "content-security-policy" in always
    assert _headers(template, distribution["DefaultCacheBehavior"]) == always
    (api,) = distribution["CacheBehaviors"]
    assert _headers(template, api) == {**always, "cache-control": "no-store"}
    assert re.search(r"~\^/api/\s+no-store;", _NGINX)


def test_assets_are_kept_for_good_and_uploaded_before_the_page(template: Template) -> None:
    uploads = template.find_resources("Custom::CDKBucketDeployment")
    (assets,) = (key for key, it in uploads.items() if it["Properties"].get("Include"))
    (page,) = uploads.keys() - {assets}

    forever = uploads[assets]["Properties"]["SystemMetadata"]["cache-control"]
    assert f'~^/assets/       "{forever}";' in _NGINX
    assert uploads[assets]["Properties"]["Include"] == ["assets/*"]
    assert uploads[page]["Properties"]["SystemMetadata"]["cache-control"] == "no-cache"
    assert uploads[page]["Properties"]["Exclude"] == ["assets/*"]
    assert assets in uploads[page]["DependsOn"]
    # Somebody may still have the old page open.
    assert not any(it["Properties"]["Prune"] for it in uploads.values())


def test_api_answers_are_never_cached_or_replaced(distribution: Mapping[str, Any]) -> None:
    (api,) = distribution["CacheBehaviors"]
    assert api["PathPattern"] == "/api/*"
    assert "DELETE" in api["AllowedMethods"]
    # AWS's own CachingDisabled and AllViewerExceptHostHeader.
    assert api["CachePolicyId"] == "4135ea2d-6df8-44a3-9df3-4b5a84be39ad"
    assert api["OriginRequestPolicyId"] == "b689b0a8-53d0-40ab-baf2-68738e2966ac"
    # These apply to every behavior, and would turn the API's own 404 into the page.
    assert "CustomErrorResponses" not in distribution


def test_only_the_distribution_can_read_the_bucket(template: Template) -> None:
    template.has_resource_properties(
        "AWS::S3::Bucket",
        {
            "PublicAccessBlockConfiguration": {
                "BlockPublicAcls": True,
                "BlockPublicPolicy": True,
                "IgnorePublicAcls": True,
                "RestrictPublicBuckets": True,
            }
        },
    )
    (policy,) = template.find_resources("AWS::S3::BucketPolicy").values()
    allowed = [
        statement
        for statement in policy["Properties"]["PolicyDocument"]["Statement"]
        if statement["Effect"] == "Allow"
    ]
    assert [it["Principal"] for it in allowed] == [{"Service": "cloudfront.amazonaws.com"}]
    assert "AWS:SourceArn" in allowed[0]["Condition"]["StringEquals"]


def test_the_domain_has_a_certificate_and_both_kinds_of_address(
    template: Template, distribution: Mapping[str, Any]
) -> None:
    assert distribution["Aliases"] == ["play.example.com"]
    template.has_resource_properties(
        "AWS::CertificateManager::Certificate",
        {"DomainName": "play.example.com", "ValidationMethod": "DNS"},
    )
    for record_type in ("A", "AAAA"):
        template.has_resource_properties(
            "AWS::Route53::RecordSet", {"Name": "play.example.com.", "Type": record_type}
        )
    template.has_output("*", {"Value": "https://play.example.com"})


def test_every_function_that_sends_email_links_to_the_site(template: Template) -> None:
    functions = template.find_resources(
        "AWS::Lambda::Function",
        {
            "Properties": {
                "Environment": {"Variables": Match.object_like({"TRICKSY_EMAIL_SENDER": "ses"})}
            }
        },
    )
    assert len(functions) == 3
    for function in functions.values():
        variables = function["Properties"]["Environment"]["Variables"]
        assert variables["TRICKSY_WEB_URL"] == "https://play.example.com"


def test_a_domain_outside_the_zone_is_refused() -> None:
    """Its certificate would wait forever for a record that cannot be written."""
    with pytest.raises(RuntimeError, match=r"within example\.com"):
        build_stack(cdk.App(context=WITHOUT_BUNDLING), TRICKSY_WEB_DOMAIN="play.badexample.com")


@pytest.mark.parametrize(
    ("file", "uri", "expected"),
    [
        ("site_paths.js", "/", "/index.html"),
        ("site_paths.js", "/games/ABCD", "/index.html"),
        ("site_paths.js", "/verify-email", "/index.html"),
        ("site_paths.js", "/icon.svg", "/icon.svg"),
        ("site_paths.js", "/assets/index-Ab_1-2.js", "/assets/index-Ab_1-2.js"),
        ("api_paths.js", "/api/players/me", "/players/me"),
        ("api_paths.js", "/api/games/api/moves", "/games/api/moves"),
        (
            "api_paths.js",
            "/api/players/me/contacts/a%2Bb%40example.com",
            "/players/me/contacts/a%2Bb%40example.com",
        ),
    ],
)
def test_paths_are_rewritten(file: str, uri: str, expected: str) -> None:
    """Run in Node, which CDK needs anyway."""
    event = json.dumps({"request": {"uri": uri}})
    source = (_ROOT / "infra" / file).read_text()
    script = f"{source}\nprocess.stdout.write(handler({event}).uri)"
    result = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
    assert result.stdout == expected
