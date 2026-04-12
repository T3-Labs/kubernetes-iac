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
        rabbitmq_user: str = "user",
        rabbitmq_password: str = "password",
        rabbitmq_erlang_cookie: str = "secretcookie",
        opts: Optional[pulumi.ResourceOptions] = None
    ) -> None:
        super().__init__('custom:services:RabbitMQService', resource_name, None, opts)

        self.username = rabbitmq_user
        self.password = rabbitmq_password

        rabbitmq_values = {
            "auth": {
                "username": rabbitmq_user,
                "password": rabbitmq_password,
                "erlangCookie": rabbitmq_erlang_cookie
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
                "annotations": {
                    "traefik.ingress.kubernetes.io/router.entrypoints": "web",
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

        self.url = pulumi.Output.from_input(domain).apply(lambda d: f"http://{d}")

        self.register_outputs({
            "management_url": self.url,
        })
