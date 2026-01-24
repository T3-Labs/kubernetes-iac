import pulumi
from pulumi_kubernetes import Provider
from pulumi_kubernetes.helm.v3 import Release, ReleaseArgs, RepositoryOptsArgs
from typing import Optional


class RedisOperator(pulumi.ComponentResource):
    """
    Installs the OT-CONTAINER-KIT Redis Operator via Helm chart.
    """

    def __init__(
        self,
        resource_name: str,
        kubernetes_provider: Provider,
        namespace: str = "ot-operators",
        opts: Optional[pulumi.ResourceOptions] = None
    ) -> None:
        """
        Initializes the Redis Operator installation.

        Args:
            resource_name: The unique name for this resource.
            kubernetes_provider: The Pulumi Kubernetes provider instance.
            namespace: Kubernetes namespace for the operator.
            opts: Additional Pulumi resource options.
        """
        super().__init__('custom:redis:Operator', resource_name, None, opts)

        self.release = Release(
            f"{resource_name}-release",
            args=ReleaseArgs(
                name="redis-operator",
                chart="redis-operator",
                repository_opts=RepositoryOptsArgs(
                    repo="https://ot-container-kit.github.io/helm-charts/"
                ),
                namespace=namespace,
                create_namespace=True,
                values={
                    "featureGates": {
                        "GenerateConfigInInitContainer": True
                    },
                    "resources": {
                        "requests": {
                            "cpu": "50m",
                            "memory": "64Mi"
                        },
                        "limits": {
                            "cpu": "200m",
                            "memory": "256Mi"
                        }
                    }
                },
                timeout=600,
            ),
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)
        )

        self.namespace = namespace
        self.register_outputs({
            "namespace": self.namespace
        })
