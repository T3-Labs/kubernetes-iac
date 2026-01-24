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
            "replicaCount": 1, 
            "image": {
                "registry": "docker.io",
                "repository": "rabbitmq",
                "tag": "4.1.8-management",
                "pullPolicy": "IfNotPresent"
            },
            # "podAnnotations": { "force-update": "3" }, # Force update again
            "auth": {
                "username": "user",
                "password": "password",
                "erlangCookie": "secretcookie"
            },
            "persistence": {
                "enabled": True,
                "storageClass": "local-path",
                "size": "8Gi"
            },
            # Remove extraPlugins to avoid Bitnami Init Container crash
            # "extraPlugins": "rabbitmq_management rabbitmq_prometheus",
            "extraEnvVars": [
                { "name": "RABBITMQ_PLUGINS", "value": "rabbitmq_management,rabbitmq_prometheus" }
            ],
            "service": {
                "type": "NodePort",
                "nodePorts": {
                    "amqp": 30672,
                    "dist": 32525,
                    "manager": 31672
                }
            },
            "metrics": {
                "enabled": True,
                "plugins": "rabbitmq_prometheus",
                "serviceMonitor": {
                    "enabled": True, # Setup ServiceMonitor for Prometheus Operator
                    "additionalLabels": {
                         "release": "kube-prometheus-stack" # Ensure it matches Prometheus selector
                    }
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
            },
            "livenessProbe": {
                "enabled": True,
                "initialDelaySeconds": 120,
                "failureThreshold": 6
            },
            "readinessProbe": {
                "enabled": True,
                "initialDelaySeconds": 60,
                "failureThreshold": 6
            },
            # Explicitly enable management plugin (though chart usually does it by default)
            # "extraPlugins": "rabbitmq_management rabbitmq_prometheus" 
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
        self.amqp_url = pulumi.Output.from_input("amqp://user:password@<NODE_IP>:30672")

        self.register_outputs({
            "management_url": self.url,
            "amqp_url": self.amqp_url
        })
