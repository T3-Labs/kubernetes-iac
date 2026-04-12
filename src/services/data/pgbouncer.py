from typing import Optional

import pulumi
import pulumi_kubernetes as k8s
from pulumi_kubernetes import Provider


class CnpgPgbouncer(pulumi.ComponentResource):
    """Standalone PgBouncer with RW/RO pools and NodePort access (no TLS required)."""

    def __init__(
        self,
        resource_name: str,
        kubernetes_provider: Provider,
        cluster_namespace: str,
        cluster_name: str,
        app_secret_name: str,
        database_name: str = "appdb",
        replicas: int = 2,
        max_client_conn: int = 5000,
        default_pool_size: int = 30,
        rw_node_port: int = 30442,
        ro_node_port: int = 30443,
        opts: Optional[pulumi.ResourceOptions] = None,
    ) -> None:
        super().__init__("custom:services:CnpgPgbouncer", resource_name, None, opts)

        rw_host = pulumi.Output.from_input(cluster_name).apply(
            lambda name: f"{name}-rw.{cluster_namespace}.svc.cluster.local"
        )
        ro_host = pulumi.Output.from_input(cluster_name).apply(
            lambda name: f"{name}-ro.{cluster_namespace}.svc.cluster.local"
        )

        self._deploy_pool(
            "pgb-standalone-rw", cluster_namespace, rw_host, app_secret_name,
            database_name, replicas, max_client_conn, default_pool_size,
            kubernetes_provider,
        )
        self._create_svc(
            "pgb-standalone-rw-svc", "pgb-standalone-rw", cluster_namespace,
            rw_node_port, kubernetes_provider,
        )
        self._deploy_pool(
            "pgb-standalone-ro", cluster_namespace, ro_host, app_secret_name,
            database_name, replicas, max_client_conn, default_pool_size,
            kubernetes_provider,
        )
        self._create_svc(
            "pgb-standalone-ro-svc", "pgb-standalone-ro", cluster_namespace,
            ro_node_port, kubernetes_provider,
        )

        # PodMonitor for Prometheus to scrape PgBouncer exporter metrics
        k8s.apiextensions.CustomResource(
            f"{resource_name}-pod-monitor",
            api_version="monitoring.coreos.com/v1",
            kind="PodMonitor",
            metadata={
                "name": "pgbouncer-metrics",
                "namespace": cluster_namespace,
                "labels": {"release": "kube-prometheus-stack"},
            },
            spec={
                "selector": {
                    "matchExpressions": [{
                        "key": "app",
                        "operator": "In",
                        "values": ["pgb-standalone-rw", "pgb-standalone-ro"],
                    }],
                },
                "podMetricsEndpoints": [{"port": "metrics", "interval": "15s", "path": "/metrics"}],
            },
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self),
        )

        self.rw_name = "pgb-standalone-rw"
        self.ro_name = "pgb-standalone-ro"
        self.namespace = cluster_namespace

        self.register_outputs({
            "rw_deployment": self.rw_name,
            "ro_deployment": self.ro_name,
            "namespace": self.namespace,
        })

    def _deploy_pool(
        self, name, namespace, target_host, app_secret_name, database_name,
        replicas, max_client_conn, default_pool_size, provider,
    ) -> None:
        k8s.core.v1.ConfigMap(
            f"{name}-config",
            metadata=k8s.meta.v1.ObjectMetaArgs(name=f"{name}-config", namespace=namespace),
            data={
                "pgbouncer.ini": f"""[databases]
{database_name} = host={target_host} port=5432 dbname={database_name}
* = host={target_host} port=5432

[pgbouncer]
listen_addr = 0.0.0.0
listen_port = 5432
auth_type = scram-sha-256
auth_file = /etc/pgbouncer/userlist.txt
pool_mode = transaction
max_client_conn = {max_client_conn}
default_pool_size = {default_pool_size}
min_pool_size = 5
reserve_pool_size = 5
reserve_pool_timeout = 3
server_reset_query = DISCARD ALL
server_check_query = SELECT 1
server_check_delay = 10
log_connections = 1
log_disconnections = 1
log_pooler_errors = 1
stats_period = 60
ignore_startup_parameters = extra_float_digits,geqo
""",
            },
            opts=pulumi.ResourceOptions(provider=provider, parent=self),
        )

        k8s.apps.v1.Deployment(
            name,
            metadata=k8s.meta.v1.ObjectMetaArgs(name=name, namespace=namespace),
            spec=k8s.apps.v1.DeploymentSpecArgs(
                replicas=replicas,
                selector=k8s.meta.v1.LabelSelectorArgs(match_labels={"app": name}),
                template=k8s.core.v1.PodTemplateSpecArgs(
                    metadata=k8s.meta.v1.ObjectMetaArgs(labels={"app": name}),
                    spec=k8s.core.v1.PodSpecArgs(
                        security_context=k8s.core.v1.PodSecurityContextArgs(
                            run_as_user=70,
                            run_as_group=70,
                            fs_group=70,
                            run_as_non_root=True,
                        ),
                        containers=[
                            k8s.core.v1.ContainerArgs(
                                name="pgbouncer",
                                image="edoburu/pgbouncer:1.23.1-p3",
                                ports=[k8s.core.v1.ContainerPortArgs(container_port=5432, name="postgres")],
                                env=[
                                    k8s.core.v1.EnvVarArgs(name="AUTH_TYPE", value="scram-sha-256"),
                                    k8s.core.v1.EnvVarArgs(name="SERVER_TLS_SSLMODE", value="require"),
                                    k8s.core.v1.EnvVarArgs(name="CLIENT_TLS_SSLMODE", value="disable"),
                                    k8s.core.v1.EnvVarArgs(name="DB_HOST", value=target_host),
                                    k8s.core.v1.EnvVarArgs(name="DB_PORT", value="5432"),
                                    k8s.core.v1.EnvVarArgs(
                                        name="DB_USER",
                                        value_from=k8s.core.v1.EnvVarSourceArgs(
                                            secret_key_ref=k8s.core.v1.SecretKeySelectorArgs(
                                                name=app_secret_name, key="username",
                                            )
                                        ),
                                    ),
                                    k8s.core.v1.EnvVarArgs(
                                        name="DB_PASSWORD",
                                        value_from=k8s.core.v1.EnvVarSourceArgs(
                                            secret_key_ref=k8s.core.v1.SecretKeySelectorArgs(
                                                name=app_secret_name, key="password",
                                            )
                                        ),
                                    ),
                                    k8s.core.v1.EnvVarArgs(name="POOL_MODE", value="transaction"),
                                    k8s.core.v1.EnvVarArgs(name="MAX_CLIENT_CONN", value=str(max_client_conn)),
                                    k8s.core.v1.EnvVarArgs(name="DEFAULT_POOL_SIZE", value=str(default_pool_size)),
                                ],
                                resources=k8s.core.v1.ResourceRequirementsArgs(
                                    requests={"cpu": "100m", "memory": "128Mi"},
                                    limits={"cpu": "500m", "memory": "256Mi"},
                                ),
                                liveness_probe=k8s.core.v1.ProbeArgs(
                                    tcp_socket=k8s.core.v1.TCPSocketActionArgs(port=5432),
                                    initial_delay_seconds=10, period_seconds=10,
                                ),
                                readiness_probe=k8s.core.v1.ProbeArgs(
                                    tcp_socket=k8s.core.v1.TCPSocketActionArgs(port=5432),
                                    initial_delay_seconds=5, period_seconds=5,
                                ),
                            ),
                            k8s.core.v1.ContainerArgs(
                                name="exporter",
                                image="prometheuscommunity/pgbouncer-exporter:0.8.0",
                                ports=[k8s.core.v1.ContainerPortArgs(container_port=9127, name="metrics")],
                                env=[
                                    k8s.core.v1.EnvVarArgs(
                                        name="PGBOUNCER_EXPORTER_CONNECTION_STRING",
                                        value="postgres://pgbouncer:pgbouncer@localhost:5432/pgbouncer?sslmode=disable",
                                    ),
                                ],
                                resources=k8s.core.v1.ResourceRequirementsArgs(
                                    requests={"cpu": "25m", "memory": "32Mi"},
                                    limits={"cpu": "100m", "memory": "64Mi"},
                                ),
                            ),
                        ],
                    ),
                ),
            ),
            opts=pulumi.ResourceOptions(provider=provider, parent=self),
        )

    def _create_svc(self, name, target_name, namespace, node_port, provider) -> None:
        k8s.core.v1.Service(
            name,
            metadata=k8s.meta.v1.ObjectMetaArgs(name=name, namespace=namespace),
            spec=k8s.core.v1.ServiceSpecArgs(
                type="NodePort",
                selector={"app": target_name},
                ports=[
                    k8s.core.v1.ServicePortArgs(
                        name="postgres", port=5432, target_port=5432,
                        node_port=node_port, protocol="TCP",
                    )
                ],
            ),
            opts=pulumi.ResourceOptions(provider=provider, parent=self),
        )
