import pulumi
from pulumi_kubernetes.helm.v3 import Release, ReleaseArgs, RepositoryOptsArgs
from pulumi_kubernetes import Provider
from typing import Optional


class RabbitMQService(pulumi.ComponentResource):
    """
    Deploys RabbitMQ (Bitnami) for message brokering.
    """

    def __init__(
        self,
        resource_name: str,
        kubernetes_provider: Provider,
        namespace: str = "rabbitmq",
        domain: str = "rabbitmq.local",
        issuer_name: str = "letsencrypt-production",
        opts: Optional[pulumi.ResourceOptions] = None
    ) -> None:
        """
        Initializes RabbitMQ deployment.

        Args:
            resource_name: The unique name for this resource.
            kubernetes_provider: The Pulumi Kubernetes provider instance.
            namespace: Kubernetes namespace.
            domain: Domain name for RabbitMQ Management Ingress.
            issuer_name: ClusterIssuer name to request TLS certificates.
            opts: Additional Pulumi resource options.
        """
        super().__init__('custom:services:RabbitMQService', resource_name, None, opts)

        rabbitmq_values = {
            "auth": {
                "username": "user",
                "password": "password",
                "erlangCookie": "secretcookie"
            },
            "persistence": {
                "enabled": False
            },
            "service": {
                "type": "NodePort",
                "nodePorts": {
                    "amqp": 30672,
                    "dist": 32525,
                    "manager": 31672
                }
            },
            "ingress": {
                "enabled": True,
                "hostname": domain,
                "path": "/",
                "pathType": "Prefix",
                "ingressClassName": "traefik-ingress-release",
                "servicePort": 15672,
                "tls": [
                    {
                        "hosts": [domain],
                        "secretName": "rabbitmq-tls"
                    }
                ],
                "annotations": {
                    "cert-manager.io/cluster-issuer": issuer_name,
                    "kubernetes.io/ingress.class": "traefik",
                    "traefik.ingress.kubernetes.io/router.entrypoints": "websecure",
                    "traefik.ingress.kubernetes.io/router.tls": "true",
                    "pulumi.com/skipAwait": "true",
                }
            }
        }

        self.release = Release(
            f"{resource_name}-chart",
            args=ReleaseArgs(
                name="rabbitmq",
                chart="rabbitmq",
                repository_opts=RepositoryOptsArgs(
                    repo="https://charts.bitnami.com/bitnami"
                ),
                namespace=namespace,
                create_namespace=True,
                values=rabbitmq_values,
                timeout=1800,
                skip_await=True,  # Don't wait for full rollout
            ),
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)
        )

        self.url = pulumi.Output.from_input(domain).apply(lambda d: f"https://{d}")
        self.amqp_url = pulumi.Output.from_input("amqp://user:password@<NODE_IP>:30672")

        self.register_outputs({
            "management_url": self.url,
            "amqp_url": self.amqp_url
        })
