from typing import Optional

import pulumi
import pulumi_kubernetes as k8s
from pulumi_kubernetes import Provider


class CnpgCluster(pulumi.ComponentResource):
    """CloudNativePG PostgreSQL cluster with HA, tuning, and S3 backups."""

    def __init__(
        self,
        resource_name: str,
        kubernetes_provider: Provider,
        namespace: str = "cnpg-database",
        storage_class: str = "local-path",
        volume_size: str = "20Gi",
        instances: int = 2,
        postgres_version: str = "16",
        database_name: str = "appdb",
        app_username: str = "appuser",
        app_password: str = "apppassword",
        superuser_password: str = "postgrespassword",
        minio_access_key: str = "minioadmin",
        minio_secret_key: str = "minioadmin",
        opts: Optional[pulumi.ResourceOptions] = None,
    ) -> None:
        super().__init__("custom:services:CnpgCluster", resource_name, None, opts)
        prov = pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)

        ns = k8s.core.v1.Namespace(
            f"{resource_name}-ns",
            metadata=k8s.meta.v1.ObjectMetaArgs(name=namespace),
            opts=prov,
        )
        ns_dep = pulumi.ResourceOptions(
            provider=kubernetes_provider, parent=self, depends_on=[ns]
        )

        app_secret = k8s.core.v1.Secret(
            f"{resource_name}-app-secret",
            metadata=k8s.meta.v1.ObjectMetaArgs(namespace=namespace),
            string_data={"username": app_username, "password": app_password},
            opts=ns_dep,
        )

        superuser_secret = k8s.core.v1.Secret(
            f"{resource_name}-superuser-secret",
            metadata=k8s.meta.v1.ObjectMetaArgs(namespace=namespace),
            string_data={"username": "postgres", "password": superuser_password},
            opts=ns_dep,
        )

        k8s.core.v1.Secret(
            f"{resource_name}-backup-secret",
            metadata=k8s.meta.v1.ObjectMetaArgs(
                name="backup-secret", namespace=namespace
            ),
            string_data={
                "ACCESS_KEY_ID": minio_access_key,
                "ACCESS_KEY_SECRET": minio_secret_key,
            },
            opts=ns_dep,
        )

        pg_parameters = {
            "wal_level": "replica",
            "max_wal_senders": "10",
            "max_replication_slots": "10",
            "wal_keep_size": "2GB",
            "checkpoint_timeout": "15min",
            "checkpoint_completion_target": "0.9",
            "max_wal_size": "4GB",
            "min_wal_size": "1GB",
            "synchronous_commit": "on",
            "autovacuum": "on",
            "autovacuum_max_workers": "5",
            "autovacuum_naptime": "30s",
            "autovacuum_vacuum_scale_factor": "0.05",
            "autovacuum_analyze_scale_factor": "0.02",
            "autovacuum_vacuum_cost_limit": "2000",
            "shared_buffers": "512MB",
            "effective_cache_size": "1536MB",
            "work_mem": "8MB",
            "maintenance_work_mem": "512MB",
            "max_connections": "200",
            "idle_in_transaction_session_timeout": "60s",
            "statement_timeout": "30s",
            "log_autovacuum_min_duration": "1s",
            "log_checkpoints": "on",
            "shared_preload_libraries": "timescaledb",
        }

        cluster = k8s.apiextensions.CustomResource(
            f"{resource_name}-cluster",
            api_version="postgresql.cnpg.io/v1",
            kind="Cluster",
            metadata={"name": "pg-cluster-primary", "namespace": namespace},
            spec={
                "instances": instances,
                "imageName": f"timescale/timescaledb-ha:pg{postgres_version}-ts2.17.2-all",
                "resources": {
                    "requests": {"memory": "512Mi", "cpu": "500m"},
                    "limits": {"memory": "2Gi", "cpu": "1"},
                },
                "affinity": {
                    "enablePodAntiAffinity": True,
                    "topologyKey": "kubernetes.io/hostname",
                },
                "primaryUpdateStrategy": "unsupervised",
                "superuserSecret": {"name": superuser_secret.metadata.name},
                "bootstrap": {
                    "initdb": {
                        "database": database_name,
                        "owner": app_username,
                        "secret": {"name": app_secret.metadata.name},
                        "postInitTemplateSQL": [
                            'CREATE EXTENSION IF NOT EXISTS "pg_stat_statements";',
                            'CREATE EXTENSION IF NOT EXISTS "timescaledb";',
                            'CREATE EXTENSION IF NOT EXISTS "postgis";',
                            'CREATE EXTENSION IF NOT EXISTS "postgis_topology";',
                        ],
                    }
                },
                "storage": {"size": volume_size, "storageClass": storage_class},
                "backup": {
                    "barmanObjectStore": {
                        "destinationPath": "s3://pg-backups/",
                        "endpointURL": "http://minio:9000",
                        "s3Credentials": {
                            "accessKeyId": {
                                "name": "backup-secret",
                                "key": "ACCESS_KEY_ID",
                            },
                            "secretAccessKey": {
                                "name": "backup-secret",
                                "key": "ACCESS_KEY_SECRET",
                            },
                        },
                    },
                    "retentionPolicy": "30d",
                },
                "replicationSlots": {
                    "highAvailability": {"enabled": True},
                    "updateInterval": 30,
                },
                "postgresql": {"parameters": pg_parameters},
                "monitoring": {"enablePodMonitor": True},
            },
            opts=pulumi.ResourceOptions(
                provider=kubernetes_provider,
                parent=self,
                depends_on=[ns, app_secret, superuser_secret],
            ),
        )

        self.cluster_name = cluster.metadata["name"]
        self.namespace = namespace
        self.app_username = app_username
        self.app_password = app_password
        self.database_name = database_name
        self.app_secret_name = app_secret.metadata.name
        self.rw_service = "pg-cluster-rw"
        self.ro_service = "pg-cluster-ro"

        self.register_outputs({
            "cluster_name": self.cluster_name,
            "namespace": self.namespace,
            "rw_service": self.rw_service,
            "ro_service": self.ro_service,
            "app_secret_name": self.app_secret_name,
        })
