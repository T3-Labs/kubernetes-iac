from typing import Any, Dict, Optional

import pulumi
from pulumi_kubernetes import Provider

from src.services.base import HelmService


class TempoService(HelmService):
    """Grafana Tempo distributed tracing backend (monolithic mode)."""

    def __init__(
        self,
        resource_name: str,
        kubernetes_provider: Provider,
        namespace: str = "monitoring",
        custom_values: Optional[Dict[str, Any]] = None,
        opts: Optional[pulumi.ResourceOptions] = None,
    ) -> None:
        super().__init__(
            component_type="custom:services:TempoService",
            resource_name=resource_name,
            kubernetes_provider=kubernetes_provider,
            chart="tempo",
            repo="https://grafana.github.io/helm-charts",
            namespace=namespace,
            release_name="tempo",
            default_values={
                "tempo": {
                    "repository": "grafana/tempo",
                    "tag": "2.7.1",
                    "pullPolicy": "IfNotPresent",
                    "retention": "72h",
                },
                "persistence": {"enabled": True, "size": "10Gi"},
                "serviceMonitor": {"enabled": True, "additionalLabels": {"release": "kube-prometheus-stack"}},
            },
            custom_values=custom_values,
            skip_await=True,
            opts=opts,
        )

        self.service_url = f"http://tempo.{namespace}.svc.cluster.local:3100"
        self.register_outputs({"service_url": self.service_url})
