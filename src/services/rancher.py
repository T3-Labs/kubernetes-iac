import pulumi
from pulumi_kubernetes.helm.v3 import Release, ReleaseArgs, RepositoryOptsArgs
from pulumi_kubernetes import Provider
from typing import Optional, Dict, Any

from src.utils import deep_update


class RancherDashboard(pulumi.ComponentResource):
    """
    Deploys Rancher Dashboard for Kubernetes cluster management UI.
    Uses the rancher/rancher Helm chart with Traefik ingress integration.
    """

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
        opts: Optional[pulumi.ResourceOptions] = None
    ) -> None:
        super().__init__('custom:services:RancherDashboard', resource_name, None, opts)

        default_values = {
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
        }

        if custom_values:
            deep_update(default_values, custom_values)

        release_args = ReleaseArgs(
            name="rancher",
            chart="rancher",
            repository_opts=RepositoryOptsArgs(
                repo="https://releases.rancher.com/server-charts/stable"
            ),
            namespace=namespace,
            create_namespace=True,
            values=default_values,
            timeout=1800,
        )

        if chart_version:
            release_args.version = chart_version

        self.release = Release(
            f"{resource_name}-release",
            args=release_args,
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)
        )

        self.url = f"https://{hostname}"

        self.register_outputs({
            "url": self.url,
            "namespace": namespace,
        })
