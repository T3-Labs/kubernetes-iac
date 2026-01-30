import pulumi
from pulumi_kubernetes import Provider
from pulumi_kubernetes.core.v1 import Namespace, Service, ServiceSpecArgs, ServicePortArgs
from pulumi_kubernetes.apps.v1 import Deployment, DeploymentSpecArgs
from pulumi_kubernetes.networking.v1 import Ingress, IngressSpecArgs, IngressRuleArgs, HTTPIngressRuleValueArgs, HTTPIngressPathArgs, IngressBackendArgs, IngressServiceBackendArgs, ServiceBackendPortArgs
from pulumi_kubernetes.meta.v1 import ObjectMetaArgs, LabelSelectorArgs
from pulumi_kubernetes.core.v1 import PodTemplateSpecArgs, PodSpecArgs, ContainerArgs, ContainerPortArgs
from pulumi_kubernetes.apiextensions import CustomResource
from typing import Optional


class RedisInstance(pulumi.ComponentResource):
    """
    Deploys a Redis standalone instance using the OT-CONTAINER-KIT Redis Operator CRD.
    Also creates LoadBalancer service for external access and RedisInsight for management.
    """

    def __init__(
        self,
        resource_name: str,
        kubernetes_provider: Provider,
        namespace: str = "redis",
        instance_name: str = "redis-cluster",
        external_ip: str = "192.168.2.3",
        redis_version: str = "v7.0.15",
        storage_class: str = "local-path",
        storage_size: str = "1Gi",
        exporter_enabled: bool = True,
        redisinsight_enabled: bool = True,
        redisinsight_domain: str = "redis.192.168.2.3.nip.io",
        opts: Optional[pulumi.ResourceOptions] = None
    ) -> None:
        """
        Initializes Redis Cluster deployment.

        Args:
            resource_name: The unique name for this resource.
            kubernetes_provider: The Pulumi Kubernetes provider instance.
            namespace: Kubernetes namespace for Redis.
            instance_name: Name of the Redis instance.
            external_ip: Static IP from MetalLB for LoadBalancer.
            redis_version: Redis image version.
            storage_class: StorageClass for persistence.
            storage_size: Size of the persistent volume.
            exporter_enabled: Enable redis-exporter for Prometheus metrics.
            redisinsight_enabled: Deploy RedisInsight UI.
            redisinsight_domain: Domain for RedisInsight Ingress.
            opts: Additional Pulumi resource options.
        """
        super().__init__('custom:redis:Instance', resource_name, None, opts)

        redis_labels = {
            "app": instance_name,
            "managed-by": "redis-operator"
        }

        self.namespace_resource = Namespace(
            f"{resource_name}-namespace",
            metadata=ObjectMetaArgs(
                name=namespace
            ),
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)
        )

        self.redis_cr = CustomResource(
            f"{resource_name}-redis",
            api_version="redis.redis.opstreelabs.in/v1beta2",
            kind="RedisCluster",
            metadata=ObjectMetaArgs(
                name=instance_name,
                namespace=namespace
            ),
            spec={
                "clusterSize": 3,
                "kubernetesConfig": {
                    "image": f"quay.io/opstree/redis:{redis_version}",
                    "imagePullPolicy": "IfNotPresent",
                    "resources": {
                        "requests": {
                            "cpu": "100m",
                            "memory": "128Mi"
                        },
                        "limits": {
                            "cpu": "1",
                            "memory": "1Gi"
                        }
                    }
                },
                "storage": {
                    "volumeClaimTemplate": {
                        "spec": {
                            "accessModes": ["ReadWriteOnce"],
                            "storageClassName": storage_class,
                            "resources": {
                                "requests": {
                                    "storage": storage_size
                                }
                            }
                        }
                    }
                },
                "redisExporter": {
                    "enabled": exporter_enabled,
                    "image": "quay.io/opstree/redis-exporter:v1.44.0"
                }
            },
            opts=pulumi.ResourceOptions(
                provider=kubernetes_provider,
                parent=self,
                depends_on=[self.namespace_resource]
            )
        )

        # For Redis Cluster, the service created is typically named <instance_name>-leader or just <instance_name> depending on setup.
        # We will assume a service is created for external access if we want LB, but the operator might not create an external LB service automatically.
        # We'll create our own LoadBalancer service pointing to the cluster nodes/service.
        # NOTE: Redis Cluster external access is complex. For now, we will point LB to the service created by operator.
        # Usually operator creates <name>-leader-headless and <name>-leader service.
        
        self.external_service = Service(
            f"{resource_name}-external-svc",
            metadata=ObjectMetaArgs(
                name=f"{instance_name}-external",
                namespace=namespace,
                labels=redis_labels,
                annotations={
                    "pulumi.com/skipAwait": "true"
                }
            ),
            spec=ServiceSpecArgs(
                type="LoadBalancer",
                load_balancer_ip=external_ip,
                ports=[
                    ServicePortArgs(
                        name="redis",
                        port=6379,
                        target_port=6379
                    )
                ],
                selector={
                    "app": instance_name,
                    # "role": "leader" # Might need adjustment
                }
            ),
            opts=pulumi.ResourceOptions(
                provider=kubernetes_provider,
                parent=self,
                depends_on=[self.redis_cr]
            )
        )

        if redisinsight_enabled:
            insight_labels = {"app": "redisinsight"}

            # Point to the cluster service. Usually <instance_name>-leader for Opstree Redis Cluster
            redis_service_name = f"{instance_name}-leader"

            self.redisinsight_deployment = Deployment(
                f"{resource_name}-insight-deploy",
                metadata=ObjectMetaArgs(
                    name="redisinsight",
                    namespace=namespace,
                    labels=insight_labels
                ),
                spec=DeploymentSpecArgs(
                    replicas=1,
                    selector=LabelSelectorArgs(match_labels=insight_labels),
                    template=PodTemplateSpecArgs(
                        metadata=ObjectMetaArgs(labels=insight_labels),
                        spec=PodSpecArgs(
                            containers=[
                                ContainerArgs(
                                    name="redisinsight",
                                    image="redis/redisinsight:latest",
                                    ports=[ContainerPortArgs(container_port=5540)],
                                    env=[
                                        {"name": "RI_REDIS_HOST", "value": redis_service_name},
                                        {"name": "RI_REDIS_PORT", "value": "6379"},
                                        {"name": "RI_APP_HOST", "value": "0.0.0.0"},
                                        {"name": "RI_APP_PORT", "value": "5540"}
                                    ]
                                )
                            ]
                        )
                    )
                ),
                opts=pulumi.ResourceOptions(
                    provider=kubernetes_provider,
                    parent=self,
                    depends_on=[self.namespace_resource]
                )
            )

            self.redisinsight_service = Service(
                f"{resource_name}-insight-svc",
                metadata=ObjectMetaArgs(
                    name="redisinsight",
                    namespace=namespace,
                    labels=insight_labels
                ),
                spec=ServiceSpecArgs(
                    type="ClusterIP",
                    ports=[ServicePortArgs(port=80, target_port=5540)],
                    selector=insight_labels
                ),
                opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)
            )

            self.redisinsight_ingress = Ingress(
                f"{resource_name}-insight-ingress",
                metadata=ObjectMetaArgs(
                    name="redisinsight-ingress",
                    namespace=namespace,
                    annotations={
                        "traefik.ingress.kubernetes.io/router.entrypoints": "web",
                        "pulumi.com/skipAwait": "true"
                    }
                ),
                spec=IngressSpecArgs(
                    ingress_class_name="traefik-ingress-release",
                    rules=[
                        IngressRuleArgs(
                            host=redisinsight_domain,
                            http=HTTPIngressRuleValueArgs(
                                paths=[
                                    HTTPIngressPathArgs(
                                        path="/",
                                        path_type="Prefix",
                                        backend=IngressBackendArgs(
                                            service=IngressServiceBackendArgs(
                                                name="redisinsight",
                                                port=ServiceBackendPortArgs(number=80)
                                            )
                                        )
                                    )
                                ]
                            )
                        )
                    ]
                ),
                opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)
            )

        self.service_monitor = CustomResource(
            f"{resource_name}-monitor",
            api_version="monitoring.coreos.com/v1",
            kind="ServiceMonitor",
            metadata=ObjectMetaArgs(
                name=f"{instance_name}-monitor",
                namespace=namespace,
                labels={
                    "release": "kube-prometheus-stack"
                }
            ),
            spec={
                "selector": {
                    "matchLabels": {
                        "app": instance_name
                    }
                },
                "endpoints": [
                    {
                        "port": "redis-exporter",
                        "interval": "15s"
                    }
                ],
                "namespaceSelector": {
                    "matchNames": [namespace]
                }
            },
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)
        )

        self.redis_url = f"redis://{external_ip}:6379"
        self.internal_url = f"redis://{instance_name}-leader.{namespace}.svc.cluster.local:6379"
        self.insight_url = pulumi.Output.from_input(redisinsight_domain).apply(lambda d: f"http://{d}")

        self.register_outputs({
            "redis_url": self.redis_url,
            "internal_url": self.internal_url,
            "insight_url": self.insight_url
        })
