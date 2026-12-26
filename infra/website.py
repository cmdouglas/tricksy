"""The website on AWS (ROADMAP.md 8.7, DESIGN.md §14): the built files from S3 and ``/api/*`` from
the HTTP API, both through one CloudFront distribution, so that the page and the API share an
origin.

It serves what ``web/nginx.conf`` serves in Compose, headers included; ``tests/infra/test_site.py``
compares the two.
"""

from __future__ import annotations

from pathlib import Path

from aws_cdk import BundlingOptions, CfnOutput, DockerImage, Duration, RemovalPolicy, Stack
from aws_cdk.aws_apigatewayv2 import HttpApi
from aws_cdk.aws_certificatemanager import Certificate, CertificateValidation
from aws_cdk.aws_cloudfront import (
    AllowedMethods,
    BehaviorOptions,
    CachePolicy,
    Distribution,
    Function,
    FunctionAssociation,
    FunctionCode,
    FunctionEventType,
    FunctionRuntime,
    HeadersReferrerPolicy,
    HttpVersion,
    OriginRequestPolicy,
    PriceClass,
    ResponseCustomHeader,
    ResponseCustomHeadersBehavior,
    ResponseHeadersContentSecurityPolicy,
    ResponseHeadersContentTypeOptions,
    ResponseHeadersPolicy,
    ResponseHeadersReferrerPolicy,
    ResponseHeadersStrictTransportSecurity,
    ResponseSecurityHeadersBehavior,
    ViewerProtocolPolicy,
)
from aws_cdk.aws_cloudfront_origins import HttpOrigin, S3BucketOrigin
from aws_cdk.aws_logs import LogGroup, RetentionDays
from aws_cdk.aws_route53 import AaaaRecord, ARecord, IHostedZone, RecordTarget
from aws_cdk.aws_route53_targets import CloudFrontTarget
from aws_cdk.aws_s3 import BlockPublicAccess, Bucket
from aws_cdk.aws_s3_deployment import BucketDeployment, CacheControl, Source
from constructs import Construct

_INFRA = Path(__file__).resolve().parent
_WEB = _INFRA.parent / "web"

_CONTENT_SECURITY_POLICY = (
    "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
)

#: Copied out first, because /asset-input is the real ``web/`` and ``npm ci`` would replace the
#: developer's own ``node_modules`` with Linux ones.
_BUNDLING = BundlingOptions(
    image=DockerImage.from_registry("node:24-alpine"),
    # As for the Lambda package: the container's user has no home directory it can write to.
    environment={"npm_config_cache": "/tmp/npm"},
    command=[
        "sh",
        "-c",
        "mkdir /tmp/web "
        "&& cp -r package.json package-lock.json tsconfig.json vite.config.ts index.html public "
        "src /tmp/web && cd /tmp/web && npm ci && npm run build && cp -r dist/. /asset-output",
    ],
)

#: Not part of the build, so a change to one is no reason to build again.
_BUNDLE_EXCLUDES = ["node_modules", "dist", "test-results", "playwright-report", "e2e"]


class Site(Construct):
    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        domain: str,
        zone: IHostedZone,
        http_api: HttpApi,
    ) -> None:
        super().__init__(scope, construct_id)

        # Public access is blocked: only the distribution may read it.
        bucket = Bucket(
            self, "Bucket", block_public_access=BlockPublicAccess.BLOCK_ALL, enforce_ssl=True
        )
        # The HTTP API's own address, without the ``https://`` that ``api_endpoint`` starts with.
        stack = Stack.of(self)
        api_host = f"{http_api.api_id}.execute-api.{stack.region}.{stack.url_suffix}"

        self.distribution = Distribution(
            self,
            "Distribution",
            domain_names=[domain],
            certificate=Certificate(
                self,
                "Certificate",
                domain_name=domain,
                validation=CertificateValidation.from_dns(zone),
            ),
            http_version=HttpVersion.HTTP2_AND_3,
            # North America and Europe, the cheapest. Everywhere else still works, from there.
            price_class=PriceClass.PRICE_CLASS_100,
            default_behavior=BehaviorOptions(
                origin=S3BucketOrigin.with_origin_access_control(bucket),
                viewer_protocol_policy=ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
                response_headers_policy=self._headers("PageHeaders"),
                function_associations=[self._on_request("SitePaths", "site_paths.js")],
            ),
            additional_behaviors={
                "/api/*": BehaviorOptions(
                    origin=HttpOrigin(api_host),
                    # Not redirected: a password sent over http should fail, not be sent twice.
                    viewer_protocol_policy=ViewerProtocolPolicy.HTTPS_ONLY,
                    allowed_methods=AllowedMethods.ALLOW_ALL,
                    # Every answer is one player's own. API Gateway needs its own Host.
                    cache_policy=CachePolicy.CACHING_DISABLED,
                    origin_request_policy=OriginRequestPolicy.ALL_VIEWER_EXCEPT_HOST_HEADER,
                    response_headers_policy=self._headers("ApiHeaders", cache_control="no-store"),
                    function_associations=[self._on_request("ApiPaths", "api_paths.js")],
                )
            },
        )

        target = RecordTarget.from_alias(CloudFrontTarget(self.distribution))
        # The final dot says that this is the whole name, not one within the zone.
        ARecord(self, "Ipv4", zone=zone, record_name=f"{domain}.", target=target)
        AaaaRecord(self, "Ipv6", zone=zone, record_name=f"{domain}.", target=target)

        self._upload(bucket)
        CfnOutput(stack, "SiteUrl", value=f"https://{domain}")

    def _on_request(self, construct_id: str, file: str) -> FunctionAssociation:
        function = Function(
            self,
            construct_id,
            code=FunctionCode.from_file(file_path=str(_INFRA / file)),
            runtime=FunctionRuntime.JS_2_0,
        )
        return FunctionAssociation(function=function, event_type=FunctionEventType.VIEWER_REQUEST)

    def _headers(
        self, construct_id: str, *, cache_control: str | None = None
    ) -> ResponseHeadersPolicy:
        custom = cache_control and ResponseCustomHeadersBehavior(
            custom_headers=[
                ResponseCustomHeader(header="Cache-Control", value=cache_control, override=True)
            ]
        )
        return ResponseHeadersPolicy(
            self,
            construct_id,
            security_headers_behavior=ResponseSecurityHeadersBehavior(
                content_security_policy=ResponseHeadersContentSecurityPolicy(
                    content_security_policy=_CONTENT_SECURITY_POLICY, override=True
                ),
                content_type_options=ResponseHeadersContentTypeOptions(override=True),
                referrer_policy=ResponseHeadersReferrerPolicy(
                    referrer_policy=HeadersReferrerPolicy.SAME_ORIGIN, override=True
                ),
                strict_transport_security=ResponseHeadersStrictTransportSecurity(
                    access_control_max_age=Duration.days(365), override=True
                ),
            ),
            custom_headers_behavior=custom or None,
        )

    def _upload(self, bucket: Bucket) -> None:
        """The assets, then the page that names them, so that no visitor gets a page whose assets
        are missing. Old assets stay, for whoever still has the old page open."""
        source = Source.asset(str(_WEB), exclude=_BUNDLE_EXCLUDES, bundling=_BUNDLING)
        logs = LogGroup(
            self,
            "UploadLogGroup",
            retention=RetentionDays.ONE_MONTH,
            removal_policy=RemovalPolicy.DESTROY,
        )
        assets = BucketDeployment(
            self,
            "Assets",
            destination_bucket=bucket,
            sources=[source],
            exclude=["*"],
            include=["assets/*"],
            prune=False,
            log_group=logs,
            # Vite puts a hash in each name, so what a name holds never changes.
            cache_control=[CacheControl.from_string("public, max-age=31536000, immutable")],
        )
        page = BucketDeployment(
            self,
            "Page",
            destination_bucket=bucket,
            sources=[source],
            exclude=["assets/*"],
            prune=False,
            log_group=logs,
            cache_control=[CacheControl.from_string("no-cache")],
        )
        page.node.add_dependency(assets)
