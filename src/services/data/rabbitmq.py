from typing import Optional

import pulumi
from pulumi_kubernetes import Provider

from src.services.base import HelmService


class RabbitMQService(HelmService):
    """RabbitMQ (Bitnami) message broker with management UI."""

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
        opts: Optional[pulumi.ResourceOptions] = None,
    ) -> None:
        super().__init__(
            component_type="custom:services:RabbitMQService",
            resource_name=resource_name,
            kubernetes_provider=kubernetes_provider,
            chart="rabbitmq",
            repo="https://charts.bitnami.com/bitnami",
            namespace=namespace,
            release_name="rabbitmq",
            default_values={
                "auth": {
                    "username": rabbitmq_user,
                    "password": rabbitmq_password,
                    "erlangCookie": rabbitmq_erlang_cookie,
                },
                "persistence": {"enabled": False},
                "metrics": {
                    "enabled": True,
                    "serviceMonitor": {
                        "enabled": True,
                        "labels": {"release": "kube-prometheus-stack"},
                    },
                    "resources": {
                        "requests": {"cpu": "25m", "memory": "32Mi"},
                        "limits": {"cpu": "100m", "memory": "64Mi"},
                    },
                },
                "service": {
                    "type": "NodePort",
                    "nodePorts": {"amqp": 30672, "dist": 32525, "manager": 31672},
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
                    },
                },
            },
            skip_await=True,
            opts=opts,
        )

        self.username = rabbitmq_user
        self.password = rabbitmq_password
        self.url = pulumi.Output.from_input(domain).apply(lambda d: f"http://{d}")

        self.register_outputs({"management_url": self.url})
