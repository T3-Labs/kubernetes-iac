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
            custom_values: Custom Helm values to override defaults.
            opts: Additional Pulumi resource options.
        """
        super().__init__('custom:services:ArgoCDService', resource_name, None, opts)

        default_values = {
            "global": {
                "image": {
                    "tag": "v2.9.3"
                }
            },
            "server": {
                "service": {
                    "type": "LoadBalancer"
                },
                "extraArgs": [
                    "--insecure"
                ]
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
            default_values.update(custom_values)

        release_args = ReleaseArgs(
            chart="argo-cd",
            repository_opts=RepositoryOptsArgs(
                repo="https://argoproj.github.io/argo-helm"
            ),
            namespace=namespace,
            create_namespace=True,
            values=default_values,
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
            'namespace': namespace
        })
