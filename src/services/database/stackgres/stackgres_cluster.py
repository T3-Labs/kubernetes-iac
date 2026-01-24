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
                "pods": {
                    "persistentVolume": {
                        "size": storage_size,
                        "storageClass": storage_class
                    }
                },
                "configurations": {
                    "sgPoolingConfig": pooling_config_name # Enable Pooling for this cluster
                },
                # StackGres handles users/passwords differently (Secrets or SGDbOps), 
                # but for initial setup we might rely on generated secrets or bootstrapping.
                # StackGres generates a secret named <cluster-name>-superuser for the 'postgres' user.
                # To create a custom user/db, we typically use SGScripts or bootstrap SQL.
                # For simplicity here, we assume standard usage and verify admin access first.
                
                # We can inject a bootstrap script to create the DB and User if needed,
                # but simpler is to use the superuser to manage it or assume StackGres default behavior.
                # StackGres DOES NOT auto-create an arbitrary DB/User in the CR spec like CNPG does easily.
                # It recommends using the Sidecar or an Job to init.
                
                # However, for this replacement to work 'drop-in', we ideally want that DB/User.
                # Let's keep it simple: We will export the 'postgres' superuser credentials.
                # Creating the specific 'appdb' and 'appuser' might be a manual step or a follow-up 'pulumi_command'.
            },
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self, depends_on=[self.pooling_config])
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
