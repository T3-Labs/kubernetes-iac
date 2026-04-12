from typing import Any, Dict, Optional

import pulumi
from pulumi_kubernetes import Provider

from src.services.base import HelmService


class ArgoCDService(HelmService):
    """ArgoCD GitOps continuous delivery platform."""

    def __init__(
        self,
        resource_name: str,
        kubernetes_provider: Provider,
        namespace: str = "argocd",
        chart_version: Optional[str] = None,
        network_mode: str = "hostnetwork",
        domain: str = "argocd.localhost",
        issuer_name: str = "letsencrypt-production",
        custom_values: Optional[Dict[str, Any]] = None,
        opts: Optional[pulumi.ResourceOptions] = None,
    ) -> None:
        service_type = "LoadBalancer" if network_mode == "metallb" else "ClusterIP"

        super().__init__(
            component_type="custom:services:ArgoCDService",
            resource_name=resource_name,
            kubernetes_provider=kubernetes_provider,
            chart="argo-cd",
            repo="https://argoproj.github.io/argo-helm",
            namespace=namespace,
            release_name=f"{resource_name}-release",
            default_values={
                "global": {"image": {}, "domain": domain},
                "server": {
                    "service": {
                        "type": service_type,
                        "annotations": {
                            "traefik.ingress.kubernetes.io/service.serversscheme": "http",
                        },
                    },
                    "extraArgs": ["--insecure"],
                    "ingress": {
                        "enabled": True,
                        "ingressClassName": "traefik-ingress-release",
                        "annotations": {
                            "traefik.ingress.kubernetes.io/router.entrypoints": "web",
                            "traefik.ingress.kubernetes.io/service.serversscheme": "http",
                        },
                        "hosts": [domain],
                        "paths": ["/"],
                        "pathType": "Prefix",
                    },
                },
                "controller": {"replicas": 1},
                "repoServer": {"replicas": 1},
                "applicationSet": {"replicas": 1},
            },
            chart_version=chart_version,
            custom_values=custom_values,
            opts=opts,
        )

        self.register_outputs({
            "release_name": self.release.name,
            "namespace": namespace,
            "url": f"http://{domain}",
        })
