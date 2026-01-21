import pulumi
import pulumi_kubernetes as k8s
from pulumi_kubernetes import Provider
from typing import Optional


class CnpgPgbouncer(pulumi.ComponentResource):
    """
    Creates CNPG Poolers for RW and RO access with IngressRouteTCP for external access.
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
        opts: Optional[pulumi.ResourceOptions] = None
    ) -> None:
        """
        Deploys PgBouncer poolers with Traefik IngressRouteTCP exposure.

        Args:
            resource_name: Unique resource name.
            kubernetes_provider: Pulumi Kubernetes provider.
            cluster_namespace: Namespace of the CNPG cluster.
            cluster_name: Name of the CNPG Cluster.
            app_secret_name: Secret holding username/password.
            replicas: Number of pooler replicas per role.
            max_client_conn: PgBouncer max_client_conn.
            default_pool_size: PgBouncer default_pool_size.
            base_domain: Base domain for external access (e.g., "192.168.2.3.nip.io").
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
        )

        # IngressRouteTCP for external access via Traefik
        self._create_ingress_route_tcp(
            name=f"{resource_name}-rw-ingress",
            service_name=f"{resource_name}-rw",
            namespace=cluster_namespace,
            domain=f"pg-rw.{base_domain}",
            kubernetes_provider=kubernetes_provider
        )

        self._create_ingress_route_tcp(
            name=f"{resource_name}-ro-ingress",
            service_name=f"{resource_name}-ro",
            namespace=cluster_namespace,
            domain=f"pg-ro.{base_domain}",
            kubernetes_provider=kubernetes_provider
        )

        # NodePort services for direct external access (bypasses Traefik, uses TLS)
        # DataGrip can connect with sslmode=require and accept self-signed certs
        rw_nodeport = self._create_nodeport_service(
            name=f"{resource_name}-rw-nodeport",
            target_pooler_name=f"{resource_name}-rw",
            namespace=cluster_namespace,
            node_port=30432,
            kubernetes_provider=kubernetes_provider
        )

        ro_nodeport = self._create_nodeport_service(
            name=f"{resource_name}-ro-nodeport",
            target_pooler_name=f"{resource_name}-ro",
            namespace=cluster_namespace,
            node_port=30433,
            kubernetes_provider=kubernetes_provider
        )

        self.rw_name = rw_pooler.metadata["name"]
        self.ro_name = ro_pooler.metadata["name"]
        self.namespace = cluster_namespace
        self.rw_domain = f"pg-rw.{base_domain}"
        self.ro_domain = f"pg-ro.{base_domain}"
        self.rw_nodeport = 30432
        self.ro_nodeport = 30433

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
                        "type": "ClusterIP",
                        "ports": [
                            {"name": "pgbouncer", "port": 5432}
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

    def _create_ingress_route_tcp(
        self,
        name: str,
        service_name: str,
        namespace: str,
        domain: str,
        kubernetes_provider: Provider,
    ):
        match_rule = "HostSNI(`*`)"  # Wildcard - no SNI without TLS

        return k8s.apiextensions.CustomResource(
            name,
            api_version="traefik.io/v1alpha1",
            kind="IngressRouteTCP",
            metadata={"name": name, "namespace": namespace},
            spec={
                "entryPoints": ["postgresql"],
                "routes": [
                    {
                        "match": match_rule,
                        "services": [{"name": service_name, "port": 5432}],
                    }
                ],
                # TLS disabled for development - plain TCP connection
            },
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)
        )

    def _create_nodeport_service(
        self,
        name: str,
        target_pooler_name: str,
        namespace: str,
        node_port: int,
        kubernetes_provider: Provider,
    ):
        """Create a NodePort service for direct external access to PgBouncer."""
        return k8s.core.v1.Service(
            name,
            metadata=k8s.meta.v1.ObjectMetaArgs(
                name=name,
                namespace=namespace,
            ),
            spec=k8s.core.v1.ServiceSpecArgs(
                type="NodePort",
                selector={"app": target_pooler_name},
                ports=[
                    k8s.core.v1.ServicePortArgs(
                        name="pgbouncer",
                        port=5432,
                        target_port=5432,
                        node_port=node_port,
                        protocol="TCP",
                    )
                ],
            ),
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)
        )
