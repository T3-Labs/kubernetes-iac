import pulumi
from pulumi_kubernetes.apiextensions import CustomResource
from pulumi_kubernetes import Provider
from typing import Optional

class StackGresCluster(pulumi.ComponentResource):
    """
    Deploys a StackGres Cluster (SGCluster) with Pooling (SGPoolingConfig).
    """

    def __init__(
        self,
        resource_name: str,
        kubernetes_provider: Provider,
        namespace: str,
        postgres_version: str = "16",
        instances: int = 2,
        storage_class: str = "local-path",
        storage_size: str = "20Gi",
        db_name: str = "appdb",
        app_user: str = "appuser",
        app_password: str = "apppassword",
        admin_password: str = "postgrespassword",
        opts: Optional[pulumi.ResourceOptions] = None
    ) -> None:
        super().__init__('custom:services:StackGresCluster', resource_name, None, opts)

        # 1. SGPoolingConfig (PgBouncer Configuration)
        # Defines a pooling config named 'transaction-pooling'
        pooling_config_name = "transaction-pooling"
        
        self.pooling_config = CustomResource(
            f"{resource_name}-pooling-config",
            api_version="stackgres.io/v1",
            kind="SGPoolingConfig",
            metadata={
                "name": pooling_config_name,
                "namespace": namespace
            },
            spec={
                "pgBouncer": {
                    "pgbouncer.ini": {
                        "pgbouncer": {
                            "pool_mode": "transaction",
                            "max_client_conn": "5000",
                            "default_pool_size": "20",
                            "min_pool_size": "5",
                        }
                    }
                }
            },
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)
        )

        # 1.1 SGInstanceProfile (Resource Limits)
        # Create a profile with reduced resources for constrained environments
        profile_name = f"{resource_name}-profile"
        self.instance_profile = CustomResource(
            f"{resource_name}-profile",
            api_version="stackgres.io/v1",
            kind="SGInstanceProfile",
            metadata={
                "name": profile_name,
                "namespace": namespace
            },
            spec={
                "cpu": "100m",
                "memory": "256Mi"
            },
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)
        )

        # 1.2 SGPostgresConfig (PostgreSQL Configuration)
        # Required when not using Pooling or to define specific PG settings
        pg_config_name = f"{resource_name}-pg-config"
        self.postgres_config = CustomResource(
            f"{resource_name}-pg-config",
            api_version="stackgres.io/v1",
            kind="SGPostgresConfig",
            metadata={
                "name": pg_config_name,
                "namespace": namespace
            },
            spec={
                "postgresVersion": postgres_version,
                "postgresql.conf": {
                    "shared_buffers": "64MB",
                    "max_connections": "50"
                }
            },
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)
        )

        # 2. SGCluster (The Database Cluster)
        self.cluster = CustomResource(
            f"{resource_name}-sgcluster",
            api_version="stackgres.io/v1",
            kind="SGCluster",
            metadata={
                "name": resource_name,
                "namespace": namespace
            },
            spec={
                "postgres": {
                    "version": postgres_version
                },
                "instances": instances,
                "sgInstanceProfile": profile_name,
                "pods": {
                    "persistentVolume": {
                        "size": storage_size,
                        "storageClass": storage_class
                    }
                },
                "configurations": {
                    "sgPostgresConfig": pg_config_name
                },
                # StackGres handles users/passwords differently (Secrets or SGDbOps), 
                # but for initial setup we might rely on generated secrets or bootstrapping.
                # StackGres generates a secret named <cluster-name>-superuser for the 'postgres' user.
            },
            opts=pulumi.ResourceOptions(
                provider=kubernetes_provider, 
                parent=self, 
                depends_on=[self.instance_profile, self.postgres_config]
            )
        )

        self.cluster_name = resource_name
        self.namespace = namespace

        # External Access Services (NodePort)
        from pulumi_kubernetes.core.v1 import Service, ServiceSpecArgs, ServicePortArgs
        from pulumi_kubernetes.meta.v1 import ObjectMetaArgs

        self.external_rw_service = Service(
            f"{resource_name}-external-rw",
            metadata=ObjectMetaArgs(
                name=f"{resource_name}-external-rw",
                namespace=namespace
            ),
            spec=ServiceSpecArgs(
                type="NodePort",
                ports=[
                    ServicePortArgs(
                        name="postgres",
                        port=5432,
                        target_port=5432,
                        node_port=30432
                    )
                ],
                selector={
                    "app": "StackGresCluster",
                    "stackgres.io/cluster-name": resource_name,
                    "role": "primary"
                }
            ),
            opts=pulumi.ResourceOptions(
                provider=kubernetes_provider,
                parent=self,
                depends_on=[self.cluster]
            )
        )

        self.external_ro_service = Service(
            f"{resource_name}-external-ro",
            metadata=ObjectMetaArgs(
                name=f"{resource_name}-external-ro",
                namespace=namespace
            ),
            spec=ServiceSpecArgs(
                type="NodePort",
                ports=[
                    ServicePortArgs(
                        name="postgres",
                        port=5432,
                        target_port=5432,
                        node_port=30433
                    )
                ],
                selector={
                    "app": "StackGresCluster",
                    "stackgres.io/cluster-name": resource_name,
                    "role": "replica"
                }
            ),
            opts=pulumi.ResourceOptions(
                provider=kubernetes_provider,
                parent=self,
                depends_on=[self.cluster]
            )
        )

        # StackGres creates services:
        # - <cluster-name> (Read-Write)
        # - <cluster-name>-replicas (Read-Only)
        # Port is 5432 (or 6432 if pooling is strictly enforced, but usually 5432 is the service port routing to pgbouncer if enabled)
        # With sgPoolingConfig enabled, StackGres usually sets up the service to point to the pooler.
        
        self.register_outputs({
            "cluster_name": self.cluster_name,
            "namespace": self.namespace,
            "external_rw_port": 30432,
            "external_ro_port": 30433
        })
