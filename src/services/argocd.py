import pulumi
from pulumi_kubernetes.helm.v3 import Release, ReleaseArgs, RepositoryOptsArgs
from pulumi_kubernetes import Provider
from typing import Optional, Dict, Any


class ArgoCDService(pulumi.ComponentResource):
    """
    Deploys ArgoCD using Helm Chart for GitOps continuous delivery.
    
    ArgoCD is a declarative, GitOps continuous delivery tool for Kubernetes.
    """

    def __init__(
        self,
        resource_name: str,
        kubernetes_provider: Provider,
        namespace: str = "argocd",
        chart_version: Optional[str] = None,
        network_mode: str = "hostnetwork",
        domain: str = "argocd.localhost",
        custom_values: Optional[Dict[str, Any]] = None,
        opts: Optional[pulumi.ResourceOptions] = None
    ) -> None:
        """
        Initializes ArgoCD deployment.

        Args:
            resource_name: The unique name for this resource.
            kubernetes_provider: The Pulumi Kubernetes provider instance.
            namespace: Kubernetes namespace for ArgoCD deployment.
            chart_version: Specific Helm chart version to install.
            network_mode: Network mode ('hostnetwork' or 'metallb').
            domain: Domain name for Ingress (e.g., argocd.192.168.2.3.nip.io).
            custom_values: Custom Helm values to override defaults.
            opts: Additional Pulumi resource options.
        """
        super().__init__('custom:services:ArgoCDService', resource_name, None, opts)

        use_load_balancer = (network_mode == "metallb")
        service_type = "LoadBalancer" if use_load_balancer else "ClusterIP"

        default_values = {
            "global": {
                "image": {"tag": "v2.11.3"
                },
                "domain": domain
            },
            "server": {
                "service": {
                    "type": service_type,
                    "annotations": {
                        "traefik.ingress.kubernetes.io/service.serversscheme": "http"
                    }
                },
                "extraArgs": [
                    "--insecure"
                ],
                "ingress": {
                    "enabled": True,
                    "annotations": {
                        "kubernetes.io/ingress.class": "traefik",
                        "traefik.ingress.kubernetes.io/router.entrypoints": "websecure",
                        "traefik.ingress.kubernetes.io/router.tls": "true",
                        "traefik.ingress.kubernetes.io/service.serversscheme": "http",
                    },
                    "hosts": [domain],
                    "paths": ["/"],
                    "pathType": "Prefix",
                    "tls": [
                        {
                            "hosts": [domain],
                            "secretName": "argocd-server-tls"
                        }
                    ]
                }
            },
            "controller": {
                "replicas": 1
            },
            "repoServer": {
                "replicas": 1
            },
            "applicationSet": {
                "replicas": 1
            }
        }

        if custom_values:
            self._deep_update(default_values, custom_values)

        release_args = ReleaseArgs(
            chart="argo-cd",
            repository_opts=RepositoryOptsArgs(
                repo="https://argoproj.github.io/argo-helm"
            ),
            namespace=namespace,
            create_namespace=True,
            values=default_values,
            timeout=1800,  # Increased timeout to 30m
        )

        if chart_version:
            release_args.version = chart_version

        self.release = Release(
            f"{resource_name}-release",
            args=release_args,
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)
        )

        self.register_outputs({
            'release_name': self.release.name,
            'namespace': namespace,
            'url': f"https://{domain}"
        })

    def _deep_update(self, base_dict: Dict, update_dict: Dict) -> Dict:
        for key, value in update_dict.items():
            if isinstance(value, dict) and key in base_dict and isinstance(base_dict[key], dict):
                self._deep_update(base_dict[key], value)
            else:
                base_dict[key] = value
        return base_dict
