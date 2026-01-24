import pulumi
from pulumi_kubernetes.helm.v3 import Release, ReleaseArgs, RepositoryOptsArgs
from pulumi_kubernetes import Provider
from typing import Optional, Dict, Any

class StackGresOperator(pulumi.ComponentResource):
    """
    Deploys StackGres Operator using Helm Chart.
    """

    def __init__(
        self,
        resource_name: str,
        kubernetes_provider: Provider,
        namespace: str = "stackgres",
        version: str = "1.18.3", # Updated to support newer K8s versions
        enable_admin_ui: bool = True,
        enable_grafana: bool = True,
        opts: Optional[pulumi.ResourceOptions] = None
    ) -> None:
        super().__init__('custom:services:StackGresOperator', resource_name, None, opts)

        self.namespace = namespace

        default_values = {
            "adminui": {
                "service": {
                    "type": "ClusterIP",
                    # "type": "LoadBalancer" if you want external access directly, 
                    # but we usually use Ingress or PortForward for admin tools
                }
            },
            "grafana": {
                "autoEmbed": enable_grafana,
                "webHost": "kube-prometheus-stack-grafana.monitoring.svc" # Adjust if monitoring stack is external
            }
        }

        self.release = Release(
            f"{resource_name}-release",
            args=ReleaseArgs(
                name="stackgres-operator",
                chart="stackgres-operator",
                version=version,
                repository_opts=RepositoryOptsArgs(
                    repo="https://stackgres.io/downloads/stackgres-k8s/stackgres/helm/"
                ),
                namespace=namespace,
                create_namespace=True,
                values=default_values,
                timeout=600,
            ),
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)
        )

        self.register_outputs({
            "namespace": namespace,
            "release_name": self.release.name
        })
