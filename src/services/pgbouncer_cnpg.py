import pulumi
import pulumi_kubernetes as k8s
from pulumi_kubernetes import Provider
from typing import Optional


class CnpgPgbouncer(pulumi.ComponentResource):
    """
    Creates CNPG Poolers for RW and RO access with NodePort for external access.
    """

    def __init__(
        self,
        resource_name: str,
        kubernetes_provider: Provider,
        cluster_namespace: str,
        cluster_name: str,
        app_secret_name: str,
        replicas: int = 2,
        max_client_conn: int = 5000,
        default_pool_size: int = 30,
        base_domain: str = "127.0.0.1.nip.io",
        rw_node_port: int = 30432,
        ro_node_port: int = 30433,
        opts: Optional[pulumi.ResourceOptions] = None
    ) -> None:
        """
        Deploys PgBouncer poolers with NodePort for external access.

        Args:
            resource_name: Unique resource name.
            kubernetes_provider: Pulumi Kubernetes provider.
            cluster_namespace: Namespace of the CNPG cluster.
            cluster_name: Name of the CNPG Cluster.
            app_secret_name: Secret holding username/password.
            replicas: Number of pooler replicas per role.
            max_client_conn: PgBouncer max_client_conn.
            default_pool_size: PgBouncer default_pool_size.
            base_domain: Base domain for external access.
            rw_node_port: NodePort for RW pooler (default: 30432).
            ro_node_port: NodePort for RO pooler (default: 30433).
            opts: Pulumi resource options.
        """
        super().__init__('custom:services:CnpgPgbouncer', resource_name, None, opts)

        rw_pooler = self._pooler(
            name=f"{resource_name}-rw",
            pooler_type="rw",
            kubernetes_provider=kubernetes_provider,
            namespace=cluster_namespace,
            cluster_name=cluster_name,
            app_secret_name=app_secret_name,
            replicas=replicas,
            max_client_conn=max_client_conn,
            default_pool_size=default_pool_size,
            node_port=rw_node_port,
        )

        ro_pooler = self._pooler(
            name=f"{resource_name}-ro",
            pooler_type="ro",
            kubernetes_provider=kubernetes_provider,
            namespace=cluster_namespace,
            cluster_name=cluster_name,
            app_secret_name=app_secret_name,
            replicas=replicas,
            max_client_conn=max_client_conn,
            default_pool_size=default_pool_size,
            node_port=ro_node_port,
        )

        self.rw_name = rw_pooler.metadata["name"]
        self.ro_name = ro_pooler.metadata["name"]
        self.namespace = cluster_namespace
        self.rw_domain = f"pg-rw.{base_domain}"
        self.ro_domain = f"pg-ro.{base_domain}"
        self.rw_nodeport = rw_node_port
        self.ro_nodeport = ro_node_port

        self.register_outputs({
            "rw_pooler": self.rw_name,
            "ro_pooler": self.ro_name,
            "namespace": self.namespace,
            "rw_domain": self.rw_domain,
            "ro_domain": self.ro_domain,
            "rw_nodeport": self.rw_nodeport,
            "ro_nodeport": self.ro_nodeport,
        })

    def _pooler(
        self,
        name: str,
        pooler_type: str,
        kubernetes_provider: Provider,
        namespace: str,
        cluster_name: str,
        app_secret_name: str,
        replicas: int,
        max_client_conn: int,
        default_pool_size: int,
        node_port: int,
    ) -> k8s.apiextensions.CustomResource:
        parameters = {
            "max_client_conn": str(max_client_conn),
            "default_pool_size": str(default_pool_size),
        }

        return k8s.apiextensions.CustomResource(
            name,
            api_version="postgresql.cnpg.io/v1",
            kind="Pooler",
            metadata={"name": name, "namespace": namespace},
            spec={
                "cluster": {"name": cluster_name},
                "instances": replicas,
                "type": pooler_type,
                "pgbouncer": {
                    "poolMode": "transaction",
                    "parameters": parameters,
                },
                "serviceTemplate": {
                    "spec": {
                        "type": "NodePort",
                        "ports": [
                            {
                                "name": "pgbouncer",
                                "port": 5432,
                                "targetPort": 5432,
                                "nodePort": node_port,
                                "protocol": "TCP",
                            }
                        ]
                    }
                },
                "template": {
                    "metadata": {"labels": {"app": name}},
                    "spec": {
                        "containers": [
                            {
                                "name": "pgbouncer",
                                "resources": {
                                    "requests": {"cpu": "100m", "memory": "256Mi"},
                                    "limits": {"cpu": "500m", "memory": "512Mi"}
                                }
                            }
                        ]
                    }
                }
            },
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)
        )
