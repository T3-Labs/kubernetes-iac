import pulumi
from pulumi_kubernetes.helm.v3 import Release, ReleaseArgs, RepositoryOptsArgs
from pulumi_kubernetes import Provider
from typing import Optional, Dict, Any

from src.utils import deep_update


class PromtailService(pulumi.ComponentResource):
    """
    Deploys Promtail (Log Collector for Loki).
    """

    def __init__(
        self,
        resource_name: str,
        kubernetes_provider: Provider,
        loki_endpoint: str, # e.g., http://loki:3100/loki/api/v1/push
        namespace: str = "monitoring",
        custom_values: Optional[Dict[str, Any]] = None,
        opts: Optional[pulumi.ResourceOptions] = None
    ) -> None:
        super().__init__('custom:services:PromtailService', resource_name, None, opts)

        # Configure Promtail to send logs to our Loki instance
        default_values = {
            "config": {
                "clients": [
                    {
                        "url": f"{loki_endpoint}/loki/api/v1/push"
                    }
                ]
            }
        }

        if custom_values:
            deep_update(default_values, custom_values)

        self.release = Release(
            f"{resource_name}-release",
            args=ReleaseArgs(
                name="promtail",
                chart="promtail",
                repository_opts=RepositoryOptsArgs(
                    repo="https://grafana.github.io/helm-charts"
                ),
                namespace=namespace,
                create_namespace=True,
                values=default_values,
                timeout=300,
            ),
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)
        )

        self.register_outputs({})
