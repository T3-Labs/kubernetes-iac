import pulumi
import pulumi_kubernetes as k8s
from pulumi_kubernetes import Provider
from typing import Optional


class CnpgPgbouncer(pulumi.ComponentResource):
    """
    Creates a standalone PgBouncer deployment for development access without TLS requirement.
    Connects to CNPG cluster internally but accepts plain TCP connections externally.
    """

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
        opts: Optional[pulumi.ResourceOptions] = None
    ) -> None:
        """
        Deploys standalone PgBouncer with NodePort for external access (no TLS required).

        Args:
            resource_name: Unique resource name.
            kubernetes_provider: Pulumi Kubernetes provider.
            cluster_namespace: Namespace of the CNPG cluster.
            cluster_name: Name of the CNPG Cluster.
            app_secret_name: Secret holding username/password.
            database_name: Database name to connect to.
            replicas: Number of PgBouncer replicas.
            max_client_conn: PgBouncer max_client_conn.
            default_pool_size: PgBouncer default_pool_size.
            rw_node_port: NodePort for RW access (default: 30432).
            ro_node_port: NodePort for RO access (default: 30433).
            opts: Pulumi resource options.
        """
        super().__init__('custom:services:CnpgPgbouncer', resource_name, None, opts)

        # RW PgBouncer (connects to primary)
        # Handle Output for cluster_name correctly using apply or concat
        rw_host = pulumi.Output.from_input(cluster_name).apply(
            lambda name: f"{name}-rw.{cluster_namespace}.svc.cluster.local"
        )
        
        rw_deployment = self._create_pgbouncer_deployment(
            name="pgb-standalone-rw",
            namespace=cluster_namespace,
            target_host=rw_host,
            app_secret_name=app_secret_name,
            database_name=database_name,
            replicas=replicas,
            max_client_conn=max_client_conn,
            default_pool_size=default_pool_size,
            kubernetes_provider=kubernetes_provider,
        )

        rw_service = self._create_nodeport_service(
            name="pgb-standalone-rw-svc",
            target_name="pgb-standalone-rw",
            namespace=cluster_namespace,
            node_port=rw_node_port,
            kubernetes_provider=kubernetes_provider,
        )

        # RO PgBouncer (connects to replicas)
        ro_host = pulumi.Output.from_input(cluster_name).apply(
            lambda name: f"{name}-ro.{cluster_namespace}.svc.cluster.local"
        )

        ro_deployment = self._create_pgbouncer_deployment(
            name="pgb-standalone-ro",
            namespace=cluster_namespace,
            target_host=ro_host,
            app_secret_name=app_secret_name,
            database_name=database_name,
            replicas=replicas,
            max_client_conn=max_client_conn,
            default_pool_size=default_pool_size,
            kubernetes_provider=kubernetes_provider,
        )

        ro_service = self._create_nodeport_service(
            name="pgb-standalone-ro-svc",
            target_name="pgb-standalone-ro",
            namespace=cluster_namespace,
            node_port=ro_node_port,
            kubernetes_provider=kubernetes_provider,
        )

        self.rw_name = "pgb-standalone-rw"
        self.ro_name = "pgb-standalone-ro"
        self.namespace = cluster_namespace
        self.rw_nodeport = rw_node_port
        self.ro_nodeport = ro_node_port

        self.register_outputs({
            "rw_deployment": self.rw_name,
            "ro_deployment": self.ro_name,
            "namespace": self.namespace,
            "rw_nodeport": self.rw_nodeport,
            "ro_nodeport": self.ro_nodeport,
        })

    def _create_pgbouncer_deployment(
        self,
        name: str,
        namespace: str,
        target_host: str,
        app_secret_name: str,
        database_name: str,
        replicas: int,
        max_client_conn: int,
        default_pool_size: int,
        kubernetes_provider: Provider,
    ):
        """Create a standalone PgBouncer deployment without TLS requirement."""
        
        # ConfigMap for pgbouncer.ini
        config = k8s.core.v1.ConfigMap(
            f"{name}-config",
            metadata=k8s.meta.v1.ObjectMetaArgs(
                name=f"{name}-config",
                namespace=namespace,
            ),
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
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)
        )

        # Deployment
        deployment = k8s.apps.v1.Deployment(
            name,
            metadata=k8s.meta.v1.ObjectMetaArgs(
                name=name,
                namespace=namespace,
            ),
            spec=k8s.apps.v1.DeploymentSpecArgs(
                replicas=replicas,
                selector=k8s.meta.v1.LabelSelectorArgs(
                    match_labels={"app": name},
                ),
                template=k8s.core.v1.PodTemplateSpecArgs(
                    metadata=k8s.meta.v1.ObjectMetaArgs(
                        labels={"app": name},
                    ),
                    spec=k8s.core.v1.PodSpecArgs(
                        containers=[
                            k8s.core.v1.ContainerArgs(
                                name="pgbouncer",
                                image="edoburu/pgbouncer:latest",
                                ports=[
                                    k8s.core.v1.ContainerPortArgs(
                                        container_port=5432,
                                        name="postgres",
                                    )
                                ],
                                env=[
                                    k8s.core.v1.EnvVarArgs(
                                        name="AUTH_TYPE",
                                        value="scram-sha-256",
                                    ),
                                    k8s.core.v1.EnvVarArgs(
                                        name="SERVER_TLS_SSLMODE",
                                        value="require",
                                    ),
                                    k8s.core.v1.EnvVarArgs(
                                        name="CLIENT_TLS_SSLMODE",
                                        value="disable",
                                    ),
                                    k8s.core.v1.EnvVarArgs(
                                        name="DB_HOST",
                                        value=target_host,
                                    ),
                                    k8s.core.v1.EnvVarArgs(
                                        name="DB_PORT",
                                        value="5432",
                                    ),
                                    k8s.core.v1.EnvVarArgs(
                                        name="DB_USER",
                                        value_from=k8s.core.v1.EnvVarSourceArgs(
                                            secret_key_ref=k8s.core.v1.SecretKeySelectorArgs(
                                                name=app_secret_name,
                                                key="username",
                                            )
                                        ),
                                    ),
                                    k8s.core.v1.EnvVarArgs(
                                        name="DB_PASSWORD",
                                        value_from=k8s.core.v1.EnvVarSourceArgs(
                                            secret_key_ref=k8s.core.v1.SecretKeySelectorArgs(
                                                name=app_secret_name,
                                                key="password",
                                            )
                                        ),
                                    ),
                                    k8s.core.v1.EnvVarArgs(
                                        name="POOL_MODE",
                                        value="transaction",
                                    ),
                                    k8s.core.v1.EnvVarArgs(
                                        name="MAX_CLIENT_CONN",
                                        value=str(max_client_conn),
                                    ),
                                    k8s.core.v1.EnvVarArgs(
                                        name="DEFAULT_POOL_SIZE",
                                        value=str(default_pool_size),
                                    ),
                                    # Edoburu automatically exposes * = host=... if DB_* are set
                                ],
                                resources=k8s.core.v1.ResourceRequirementsArgs(
                                    requests={"cpu": "100m", "memory": "128Mi"},
                                    limits={"cpu": "500m", "memory": "256Mi"},
                                ),
                                liveness_probe=k8s.core.v1.ProbeArgs(
                                    tcp_socket=k8s.core.v1.TCPSocketActionArgs(port=5432),
                                    initial_delay_seconds=10,
                                    period_seconds=10,
                                ),
                                readiness_probe=k8s.core.v1.ProbeArgs(
                                    tcp_socket=k8s.core.v1.TCPSocketActionArgs(port=5432),
                                    initial_delay_seconds=5,
                                    period_seconds=5,
                                ),
                            )
                        ],
                    ),
                ),
            ),
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)
        )

        return deployment

    def _create_nodeport_service(
        self,
        name: str,
        target_name: str,
        namespace: str,
        node_port: int,
        kubernetes_provider: Provider,
    ):
        """Create a NodePort service for external access."""
        return k8s.core.v1.Service(
            name,
            metadata=k8s.meta.v1.ObjectMetaArgs(
                name=name,
                namespace=namespace,
            ),
            spec=k8s.core.v1.ServiceSpecArgs(
                type="NodePort",
                selector={"app": target_name},
                ports=[
                    k8s.core.v1.ServicePortArgs(
                        name="postgres",
                        port=5432,
                        target_port=5432,
                        node_port=node_port,
                        protocol="TCP",
                    )
                ],
            ),
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)
        )
