import pulumi
from pulumi_kubernetes.helm.v3 import Release, ReleaseArgs, RepositoryOptsArgs
from pulumi_kubernetes import Provider
from typing import Optional

class PostgresService(pulumi.ComponentResource):
    """
    Deploys PostgreSQL with PgBouncer using Bitnami Helm Chart.
    """

    def __init__(
        self,
        resource_name: str,
        kubernetes_provider: Provider,
        namespace: str = "database",
        opts: Optional[pulumi.ResourceOptions] = None
    ) -> None:
        """
        Initializes PostgreSQL deployment.

        Args:
            resource_name: The unique name for this resource.
            kubernetes_provider: The Pulumi Kubernetes provider instance.
            namespace: Kubernetes namespace.
            opts: Additional Pulumi resource options.
        """
        super().__init__('custom:services:PostgresService', resource_name, None, opts)

        postgres_values = {
            "global": {
                "storageClass": "local-path",
                "postgresql": {
                    "auth": {
                        "postgresPassword": "postgrespassword",
                        "username": "appuser",
                        "password": "apppassword",
                        "database": "appdb"
                    }
                }
            },
            "architecture": "standalone",
            "primary": {
                "persistence": {
                    "enabled": False  # Ephemeral for local dev
                },
                "service": {
                    "type": "NodePort",
                    "nodePorts": {
                        "postgresql": "30432"
                    }
                }
            },
            # Enable PgBouncer
            "pgbouncer": {
                "enabled": True,
                "service": {
                    "type": "NodePort",
                    "nodePorts": {
                        "pgbouncer": "30433"
                    }
                },
                "authUser": "appuser",
                "authPassword": "apppassword"
            }
        }

        self.release = Release(
            f"{resource_name}-chart",
            args=ReleaseArgs(
                name="postgresql",
                chart="postgresql",
                repository_opts=RepositoryOptsArgs(
                    repo="https://charts.bitnami.com/bitnami"
                ),
                namespace=namespace,
                create_namespace=True,
                values=postgres_values,
                timeout=1800,
            ),
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)
        )

        # Output connection strings for direct access and pooled access
        self.direct_port = "30432"
        self.pooled_port = "30433"
        self.username = "appuser"
        self.password = "apppassword"
        self.database = "appdb"
        
        self.register_outputs({})
