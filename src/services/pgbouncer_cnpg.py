import pulumi
import pulumi_kubernetes as k8s
from pulumi_kubernetes import Provider
from typing import Optional


class CnpgPgbouncer(pulumi.ComponentResource):
    """
    Creates CNPG Poolers for RW and RO access with dedicated services.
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
        opts: Optional[pulumi.ResourceOptions] = None
    ) -> None:
        """
        Deploys PgBouncer poolers for read/write.

        Args:
            resource_name: Unique resource name.
            kubernetes_provider: Pulumi Kubernetes provider.
            cluster_namespace: Namespace of the CNPG cluster.
            cluster_name: Name of the CNPG Cluster.
            app_secret_name: Secret holding username/password.
            replicas: Number of pooler replicas per role.
            max_client_conn: PgBouncer max_client_conn.
            default_pool_size: PgBouncer default_pool_size.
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

        # Create IngressRouteTCP for external access
        # HostSNI requires TLS to distinguish domains.
        # Passthrough=True allows the backend (PgBouncer/CNPG) to handle TLS if configured,
        # or just pass bytes if client sends SSL request.
        # However, for SNI routing to work at Traefik level, the client MUST send ClientHello with SNI.
        # Postgres SSLMode=require usually does this.

        # We assume the user config passes a domain base, but here we construct it from the pooler names temporarily
        # or rely on the user knowing to set up DNS/Hosts for:
        # pg-write.192.168.2.3.nip.io
        # pg-read.192.168.2.3.nip.io
        # To make this dynamic based on the server_ip from main would pass it down,
        # but for now we hardcode the pattern requested or use a variable if available.
        # Ideally we should pass 'base_domain' to this component.
        # As a quick fix, we'll assume a wildcard ingress or similar, but for TCP SNI we need exact match.
        # I will inject the IngressRouteTCP using a helper method.

        self._create_ingress_route_tcp(
            name=f"{resource_name}-rw-ingress",
            service_name=f"{resource_name}-rw-svc",
            namespace=cluster_namespace,
            domain_prefix="pg-write",
            kubernetes_provider=kubernetes_provider
        )

        self._create_ingress_route_tcp(
            name=f"{resource_name}-ro-ingress",
            service_name=f"{resource_name}-ro-svc",
            namespace=cluster_namespace,
            domain_prefix="pg-read",
            kubernetes_provider=kubernetes_provider
        )

        self.rw_name = rw_pooler.metadata["name"]
        self.ro_name = ro_pooler.metadata["name"]
        self.namespace = cluster_namespace

        self.rw_service = self.rw_name.apply(lambda n: f"{n}-svc")
        self.ro_service = self.ro_name.apply(lambda n: f"{n}-svc")

        self.register_outputs({
            "rw_pooler": self.rw_name,
            "ro_pooler": self.ro_name,
            "namespace": self.namespace,
            "rw_service": self.rw_service,
            "ro_service": self.ro_service,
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
                                    "requests": {
                                        "cpu": "100m",
                                        "memory": "256Mi"
                                    },
                                    "limits": {
                                        "cpu": "500m",
                                        "memory": "512Mi"
                                    }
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
        domain_prefix: str,
        kubernetes_provider: Provider,
    ):
        # We need the server IP to construct the full domain, or just accept that the user knows the domain.
        # Since we don't have the IP here easily without adding args, we will use a wildcard/regex match
        # or hardcode the nip.io suffix if we want to be precise.
        # Given the user request: pg-write.192.168.2.3.nip.io
        # We can use HostSNI(`pg-write.192.168.2.3.nip.io`) OR simpler HostSNI(`*`) if port dedicated, BUT
        # we are sharing port 5432 for both read and write, so we MUST use SNI.
        # Let's use HostSNIRegexp to be safe with the IP part.

        # Regex to match: pg-write.<anything>
        match_rule = f"HostSNIRegexp(`{domain_prefix}.+`)"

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
                "tls": {
                    "passthrough": True
                }
            },
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)
        )
