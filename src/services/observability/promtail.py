from typing import Any, Dict, Optional

import pulumi
from pulumi_kubernetes import Provider

from src.services.base import HelmService


class PromtailService(HelmService):
    """Promtail log collector that ships logs to Loki."""

    def __init__(
        self,
        resource_name: str,
        kubernetes_provider: Provider,
        loki_endpoint: str,
        namespace: str = "monitoring",
        custom_values: Optional[Dict[str, Any]] = None,
        opts: Optional[pulumi.ResourceOptions] = None,
    ) -> None:
        super().__init__(
            component_type="custom:services:PromtailService",
            resource_name=resource_name,
            kubernetes_provider=kubernetes_provider,
            chart="promtail",
            repo="https://grafana.github.io/helm-charts",
            namespace=namespace,
            release_name="promtail",
            default_values={
                "config": {
                    "clients": [{"url": f"{loki_endpoint}/loki/api/v1/push"}],
                },
            },
            custom_values=custom_values,
            timeout=300,
            opts=opts,
        )

        self.register_outputs({})
