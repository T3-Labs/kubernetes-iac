from typing import Any, Dict, Optional

import pulumi
from pulumi_kubernetes import Provider

from src.services.base import HelmService


class RancherDashboard(HelmService):
    """Rancher Dashboard for Kubernetes cluster management UI."""

    def __init__(
        self,
        resource_name: str,
        kubernetes_provider: Provider,
        hostname: str,
        namespace: str = "cattle-system",
        chart_version: Optional[str] = None,
        bootstrap_password: str = "admin",
        replicas: int = 1,
        custom_values: Optional[Dict[str, Any]] = None,
        opts: Optional[pulumi.ResourceOptions] = None,
    ) -> None:
        super().__init__(
            component_type="custom:services:RancherDashboard",
            resource_name=resource_name,
            kubernetes_provider=kubernetes_provider,
            chart="rancher",
            repo="https://releases.rancher.com/server-charts/stable",
            namespace=namespace,
            release_name="rancher",
            default_values={
                "hostname": hostname,
                "replicas": replicas,
                "bootstrapPassword": bootstrap_password,
                "ingress": {
                    "enabled": True,
                    "ingressClassName": "traefik-ingress-release",
                    "extraAnnotations": {
                        "traefik.ingress.kubernetes.io/router.entrypoints": "web,websecure",
                    },
                },
                "tls": "external",
                "useBundledSystemChart": True,
                "resources": {
                    "requests": {"cpu": "250m", "memory": "256Mi"},
                    "limits": {"cpu": "1", "memory": "1Gi"},
                },
            },
            chart_version=chart_version,
            custom_values=custom_values,
            opts=opts,
        )

        self.url = f"https://{hostname}"
        self.register_outputs({"url": self.url, "namespace": namespace})
