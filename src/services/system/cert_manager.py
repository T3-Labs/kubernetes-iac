from typing import Optional

import pulumi
import pulumi_kubernetes as k8s
from pulumi_kubernetes import Provider
from pulumi_kubernetes.apiextensions import CustomResource

from src.services.base import HelmService


class CertManagerService(HelmService):
    """cert-manager with Let's Encrypt ACME ClusterIssuers."""

    def __init__(
        self,
        resource_name: str,
        kubernetes_provider: Provider,
        email: str,
        environment: str = "production",
        enable_staging: bool = True,
        namespace: str = "cert-manager",
        chart_version: Optional[str] = None,
        opts: Optional[pulumi.ResourceOptions] = None,
    ) -> None:
        selected_env = environment.lower()
        if selected_env not in {"production", "staging"}:
            raise ValueError("environment must be 'production' or 'staging'")

        super().__init__(
            component_type="custom:services:CertManagerService",
            resource_name=resource_name,
            kubernetes_provider=kubernetes_provider,
            chart="cert-manager",
            repo="https://charts.jetstack.io",
            namespace=namespace,
            default_values={
                "installCRDs": True,
                "global": {"leaderElection": {"namespace": namespace}},
            },
            release_name=f"{resource_name}-chart",
            chart_version=chart_version,
            timeout=900,
            opts=opts,
        )

        self._create_issuer(
            f"{resource_name}-letsencrypt-production",
            "letsencrypt-production",
            email,
            "https://acme-v02.api.letsencrypt.org/directory",
            kubernetes_provider,
        )

        if enable_staging:
            self._create_issuer(
                f"{resource_name}-letsencrypt-staging",
                "letsencrypt-staging",
                email,
                "https://acme-staging-v02.api.letsencrypt.org/directory",
                kubernetes_provider,
            )

        # ServiceMonitor for cert-manager metrics
        k8s.apiextensions.CustomResource(
            f"{resource_name}-service-monitor",
            api_version="monitoring.coreos.com/v1",
            kind="ServiceMonitor",
            metadata={
                "name": "cert-manager-metrics",
                "namespace": namespace,
                "labels": {"release": "kube-prometheus-stack"},
            },
            spec={
                "selector": {"matchLabels": {"app.kubernetes.io/name": "cert-manager"}},
                "endpoints": [{"port": "http-metrics", "interval": "30s", "path": "/metrics"}],
            },
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self, depends_on=[self.release]),
        )

        self.active_issuer_name = (
            "letsencrypt-staging"
            if selected_env == "staging" and enable_staging
            else "letsencrypt-production"
        )
        self.production_issuer_name = "letsencrypt-production"
        self.staging_issuer_name = "letsencrypt-staging" if enable_staging else None

        self.register_outputs({
            "active_issuer_name": self.active_issuer_name,
            "production_issuer_name": self.production_issuer_name,
            "staging_issuer_name": self.staging_issuer_name,
        })

    def _create_issuer(
        self,
        resource_name: str,
        name: str,
        email: str,
        server_url: str,
        kubernetes_provider: Provider,
    ) -> CustomResource:
        return CustomResource(
            resource_name,
            api_version="cert-manager.io/v1",
            kind="ClusterIssuer",
            metadata={"name": name},
            spec={
                "acme": {
                    "server": server_url,
                    "email": email,
                    "privateKeySecretRef": {"name": f"{name}-private-key"},
                    "solvers": [{"http01": {"ingress": {"class": "traefik"}}}],
                }
            },
            opts=pulumi.ResourceOptions(
                provider=kubernetes_provider,
                parent=self,
                depends_on=[self.release],
            ),
        )
