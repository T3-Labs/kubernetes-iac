from typing import Any, Dict, Optional

import pulumi
from pulumi_kubernetes import Provider

from src.services.base import HelmService


class OtelCollectorService(HelmService):
    """OpenTelemetry Collector gateway that forwards traces to Tempo."""

    def __init__(
        self,
        resource_name: str,
        kubernetes_provider: Provider,
        tempo_endpoint: str,
        namespace: str = "monitoring",
        custom_values: Optional[Dict[str, Any]] = None,
        opts: Optional[pulumi.ResourceOptions] = None,
    ) -> None:
        super().__init__(
            component_type="custom:services:OtelCollectorService",
            resource_name=resource_name,
            kubernetes_provider=kubernetes_provider,
            chart="opentelemetry-collector",
            repo="https://open-telemetry.github.io/opentelemetry-helm-charts",
            namespace=namespace,
            release_name="otel-collector",
            default_values={
                "mode": "deployment",
                "image": {
                    "repository": "otel/opentelemetry-collector-contrib",
                    "tag": "0.115.0",
                },
                "config": {
                    "receivers": {
                        "otlp": {
                            "protocols": {
                                "grpc": {"endpoint": "0.0.0.0:4317"},
                                "http": {"endpoint": "0.0.0.0:4318"},
                            }
                        }
                    },
                    "processors": {"batch": {}},
                    "exporters": {
                        "otlp": {
                            "endpoint": tempo_endpoint,
                            "tls": {"insecure": True},
                        },
                        "prometheus": {
                            "endpoint": "0.0.0.0:8889",
                            "resource_to_telemetry_conversion": {"enabled": True},
                        },
                    },
                    "service": {
                        "pipelines": {
                            "traces": {
                                "receivers": ["otlp"],
                                "processors": ["batch"],
                                "exporters": ["otlp"],
                            },
                            "metrics": {
                                "receivers": ["otlp"],
                                "processors": ["batch"],
                                "exporters": ["prometheus"],
                            },
                        }
                    },
                },
                "ports": {
                    "prometheus": {"enabled": True, "containerPort": 8889, "servicePort": 8889, "protocol": "TCP"},
                },
                "serviceMonitor": {"enabled": True, "metricsEndpoints": [{"port": "prometheus"}]},
                "service": {"enabled": True, "type": "ClusterIP"},
            },
            custom_values=custom_values,
            timeout=300,
            opts=opts,
        )

        self.register_outputs({})
