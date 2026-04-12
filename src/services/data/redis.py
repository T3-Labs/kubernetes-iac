from typing import Optional

import pulumi
import pulumi_kubernetes as k8s
from pulumi_kubernetes import Provider

from src.services.base import HelmService


class RedisService(HelmService):
    """Redis (Bitnami) with RedisInsight management UI."""

    def __init__(
        self,
        resource_name: str,
        kubernetes_provider: Provider,
        namespace: str = "redis",
        domain: str = "redisinsight.localhost",
        issuer_name: str = "letsencrypt-production",
        redis_password: str = "redispassword",
        opts: Optional[pulumi.ResourceOptions] = None,
    ) -> None:
        super().__init__(
            component_type="custom:services:RedisService",
            resource_name=resource_name,
            kubernetes_provider=kubernetes_provider,
            chart="redis",
            repo="https://charts.bitnami.com/bitnami",
            namespace=namespace,
            release_name="redis",
            default_values={
                "global": {
                    "storageClass": "local-path",
                    "redis": {"password": redis_password},
                },
                "architecture": "standalone",
                "master": {
                    "persistence": {"enabled": False},
                    "service": {
                        "type": "NodePort",
                        "nodePorts": {"redis": "30379"},
                    },
                },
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
            },
            opts=opts,
        )

        self.password = redis_password
        self._deploy_redisinsight(resource_name, namespace, domain, kubernetes_provider)

        self.url = pulumi.Output.from_input(domain).apply(lambda d: f"http://{d}")
        self.register_outputs({"url": self.url})

    def _deploy_redisinsight(
        self,
        resource_name: str,
        namespace: str,
        domain: str,
        provider: Provider,
    ) -> None:
        labels = {"app": "redisinsight"}
        provider_opts = pulumi.ResourceOptions(provider=provider, parent=self)

        k8s.apps.v1.Deployment(
            f"{resource_name}-insight-deploy",
            metadata=k8s.meta.v1.ObjectMetaArgs(namespace=namespace, labels=labels),
            spec=k8s.apps.v1.DeploymentSpecArgs(
                replicas=1,
                selector=k8s.meta.v1.LabelSelectorArgs(match_labels=labels),
                template=k8s.core.v1.PodTemplateSpecArgs(
                    metadata=k8s.meta.v1.ObjectMetaArgs(labels=labels),
                    spec=k8s.core.v1.PodSpecArgs(
                        security_context=k8s.core.v1.PodSecurityContextArgs(
                            run_as_user=1000,
                            run_as_group=1000,
                            fs_group=1000,
                            run_as_non_root=True,
                        ),
                        containers=[
                            k8s.core.v1.ContainerArgs(
                                name="redisinsight",
                                image="redis/redisinsight:2.68.0",
                                ports=[k8s.core.v1.ContainerPortArgs(container_port=5540)],
                                resources=k8s.core.v1.ResourceRequirementsArgs(
                                    requests={"cpu": "50m", "memory": "128Mi"},
                                    limits={"cpu": "250m", "memory": "256Mi"},
                                ),
                            )
                        ]
                    ),
                ),
            ),
            opts=pulumi.ResourceOptions(
                provider=provider, parent=self, depends_on=[self.release]
            ),
        )

        svc = k8s.core.v1.Service(
            f"{resource_name}-insight-svc",
            metadata=k8s.meta.v1.ObjectMetaArgs(namespace=namespace, labels=labels),
            spec=k8s.core.v1.ServiceSpecArgs(
                type="ClusterIP",
                ports=[k8s.core.v1.ServicePortArgs(port=80, target_port=5540)],
                selector=labels,
            ),
            opts=provider_opts,
        )

        k8s.networking.v1.Ingress(
            f"{resource_name}-insight-ingress",
            metadata=k8s.meta.v1.ObjectMetaArgs(
                namespace=namespace,
                annotations={
                    "traefik.ingress.kubernetes.io/router.entrypoints": "web",
                    "pulumi.com/skipAwait": "true",
                },
            ),
            spec=k8s.networking.v1.IngressSpecArgs(
                ingress_class_name="traefik-ingress-release",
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
                                            name=svc.metadata.name,
                                            port=k8s.networking.v1.ServiceBackendPortArgs(
                                                number=80
                                            ),
                                        )
                                    ),
                                )
                            ]
                        ),
                    )
                ],
            ),
            opts=provider_opts,
        )
