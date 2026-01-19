import pulumi
from pulumi_kubernetes.helm.v3 import Release, ReleaseArgs, RepositoryOptsArgs
import pulumi_kubernetes as k8s
from pulumi_kubernetes import Provider
from typing import Optional, Dict, Any


class RedisService(pulumi.ComponentResource):
    """
    Deploys Redis (Bitnami) and RedisInsight for management.
    """

    def __init__(
        self,
        resource_name: str,
        kubernetes_provider: Provider,
        namespace: str = "redis",
        domain: str = "redisinsight.192.168.2.3.nip.io",
        issuer_name: str = "letsencrypt-production",
        opts: Optional[pulumi.ResourceOptions] = None
    ) -> None:
        """
        Initializes Redis and RedisInsight deployment.

        Args:
            resource_name: The unique name for this resource.
            kubernetes_provider: The Pulumi Kubernetes provider instance.
            namespace: Kubernetes namespace.
            domain: Domain name for RedisInsight Ingress.
            issuer_name: ClusterIssuer name to request TLS certificates.
            opts: Additional Pulumi resource options.
        """
        super().__init__('custom:services:RedisService', resource_name, None, opts)

        redis_values = {
            "global": {
                "storageClass": "local-path",
                "redis": {
                    "password": "redispassword"
                }
            },
            "architecture": "standalone",
            "master": {
                "persistence": {
                    "enabled": False
                },
                "service": {
                    "type": "NodePort",
                    "nodePorts": {
                        "redis": "30379"
                    }
                }
            }
        }

        redis_chart = Release(
            f"{resource_name}-chart",
            args=ReleaseArgs(
                name="redis",
                chart="redis",
                repository_opts=RepositoryOptsArgs(
                    repo="https://charts.bitnami.com/bitnami"
                ),
                namespace=namespace,
                create_namespace=True,
                values=redis_values,
                timeout=1800,
            ),
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)
        )

        app_labels = {"app": "redisinsight"}

        redis_insight_deployment = k8s.apps.v1.Deployment(
            f"{resource_name}-insight-deploy",
            metadata=k8s.meta.v1.ObjectMetaArgs(
                namespace=namespace,
                labels=app_labels
            ),
            spec=k8s.apps.v1.DeploymentSpecArgs(
                replicas=1,
                selector=k8s.meta.v1.LabelSelectorArgs(match_labels=app_labels),
                template=k8s.core.v1.PodTemplateSpecArgs(
                    metadata=k8s.meta.v1.ObjectMetaArgs(labels=app_labels),
                    spec=k8s.core.v1.PodSpecArgs(
                        containers=[
                            k8s.core.v1.ContainerArgs(
                                name="redisinsight",
                                image="redis/redisinsight:latest",
                                ports=[k8s.core.v1.ContainerPortArgs(container_port=5540)],
                            )
                        ]
                    )
                )
            ),
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self, depends_on=[redis_chart])
        )

        redis_insight_service = k8s.core.v1.Service(
            f"{resource_name}-insight-svc",
            metadata=k8s.meta.v1.ObjectMetaArgs(
                namespace=namespace,
                labels=app_labels
            ),
            spec=k8s.core.v1.ServiceSpecArgs(
                type="ClusterIP",
                ports=[k8s.core.v1.ServicePortArgs(port=80, target_port=5540)],
                selector=app_labels
            ),
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)
        )

        redis_insight_ingress = k8s.networking.v1.Ingress(
            f"{resource_name}-insight-ingress",
            metadata=k8s.meta.v1.ObjectMetaArgs(
                namespace=namespace,
                annotations={
                    "cert-manager.io/cluster-issuer": issuer_name,
                    "kubernetes.io/ingress.class": "traefik",
                    "traefik.ingress.kubernetes.io/router.entrypoints": "websecure",
                    "traefik.ingress.kubernetes.io/router.tls": "true",
                    "pulumi.com/skipAwait": "true",
                }
            ),
            spec=k8s.networking.v1.IngressSpecArgs(
                ingress_class_name="traefik",
                rules=[
                    k8s.networking.v1.IngressRuleArgs(
                        host=domain,
                        http=k8s.networking.v1.HTTPIngressRuleValueArgs(
                            paths=[
                                k8s.networking.v1.HTTPIngressPathArgs(
                                    path="/",
                                    path_type="Prefix",
                                    backend=k8s.networking.v1.IngressBackendArgs(
                                        service=k8s.networking.v1.IngressServiceBackendArgs(
                                            name=redis_insight_service.metadata.name,
                                            port=k8s.networking.v1.ServiceBackendPortArgs(number=80)
                                        )
                                    )
                                )
                            ]
                        )
                    )
                ],
                tls=[
                    k8s.networking.v1.IngressTLSArgs(
                        hosts=[domain],
                        secret_name="redisinsight-tls"
                    )
                ]
            ),
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)
        )

        self.url = pulumi.Output.from_input(domain).apply(lambda d: f"https://{d}")
        self.register_outputs({"url": self.url})

