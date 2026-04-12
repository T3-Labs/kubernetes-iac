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
        backups_enabled: bool = False,
        minio_endpoint: Optional[str] = None,
        minio_access_key: Optional[pulumi.Output] = None,
        minio_secret_key: Optional[pulumi.Output] = None,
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

        # 1.3 SGObjectStorage (Backups)
        backup_config_list = []
        if backups_enabled and minio_endpoint and minio_access_key and minio_secret_key:
            from pulumi_kubernetes.core.v1 import Secret
            
            # Create Secret for MinIO credentials in StackGres namespace
            backup_secret_name = "stackgres-backup-creds"
            backup_secret = Secret(
                f"{resource_name}-backup-secret",
                metadata={
                    "name": backup_secret_name,
                    "namespace": namespace
                },
                string_data={
                    "accessKeyId": minio_access_key,
                    "secretAccessKey": minio_secret_key
                },
                opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)
            )

            # Create SGObjectStorage resource
            backup_storage_name = "minio-backup-storage"
            self.object_storage = CustomResource(
                f"{resource_name}-object-storage",
                api_version="stackgres.io/v1",
                kind="SGObjectStorage",
                metadata={
                    "name": backup_storage_name,
                    "namespace": namespace
                },
                spec={
                    "type": "s3Compatible",
                    "s3Compatible": {
                        "bucket": "stackgres-backups",
                        "region": "us-east-1",
                        "enablePathStyleAccess": True,
                        "endpoint": minio_endpoint,
                        "awsCredentials": {
                            "secretKeySelect": {
                                "name": backup_secret_name,
                                "key": "secretAccessKey"
                            },
                            "accessKeyIdSelect": {
                                "name": backup_secret_name,
                                "key": "accessKeyId"
                            }
                        }
                    }
                },
                opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self, depends_on=[backup_secret])
            )
            
            # Configure backup path in SGCluster
            backup_config_list.append({
                "sgObjectStorage": backup_storage_name,
                "cronSchedule": "0 */6 * * *", # Every 6 hours
                "retention": 6 
            })

        # 2. SGCluster (The Database Cluster)
        cluster_spec = {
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
                # Disable anti-affinity to allow multiple pods on the same node (single-node clusters)
                "nonProductionOptions": {
                    "disableClusterPodAntiAffinity": True
                }
            }
        
        if backup_config_list:
             cluster_spec["configurations"]["backups"] = backup_config_list

        self.cluster = CustomResource(
            f"{resource_name}-sgcluster",
            api_version="stackgres.io/v1",
            kind="SGCluster",
            metadata={
                "name": resource_name,
                "namespace": namespace
            },
            spec=cluster_spec,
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
