import pulumi
import pulumi_kubernetes as k8s
from pulumi_kubernetes import Provider
from typing import Optional


class CnpgPgbouncerHpa(pulumi.ComponentResource):
    """
    Adds HPAs for PgBouncer poolers based on active connections.
    """

    def __init__(
        self,
        resource_name: str,
        kubernetes_provider: Provider,
        namespace: str,
        rw_deployment: str,
        ro_deployment: str,
        min_replicas: int = 2,
        max_replicas: int = 10,
        target_active_connections: int = 250,
        opts: Optional[pulumi.ResourceOptions] = None
    ) -> None:
        """
        Creates HPAs for RW and RO poolers.

        Args:
            resource_name: Unique resource name.
            kubernetes_provider: Pulumi Kubernetes provider.
            namespace: Namespace where poolers run.
            rw_deployment: Deployment name of RW pooler.
            ro_deployment: Deployment name of RO pooler.
            min_replicas: Minimum replicas.
            max_replicas: Maximum replicas.
            target_active_connections: Target active connections per pod.
            opts: Pulumi resource options.
        """
        super().__init__('custom:services:CnpgPgbouncerHpa', resource_name, None, opts)

        self.rw_hpa = self._make_hpa(
            name=f"{resource_name}-rw-hpa",
            deployment_name=rw_deployment,
            namespace=namespace,
            kubernetes_provider=kubernetes_provider,
            min_replicas=min_replicas,
            max_replicas=max_replicas,
            target_active_connections=target_active_connections,
        )

        self.ro_hpa = self._make_hpa(
            name=f"{resource_name}-ro-hpa",
            deployment_name=ro_deployment,
            namespace=namespace,
            kubernetes_provider=kubernetes_provider,
            min_replicas=min_replicas,
            max_replicas=max_replicas,
            target_active_connections=target_active_connections,
        )

        self.register_outputs({
            "rw_hpa": self.rw_hpa.metadata["name"],
            "ro_hpa": self.ro_hpa.metadata["name"],
        })

    def _make_hpa(
        self,
        name: str,
        deployment_name: str,
        namespace: str,
        kubernetes_provider: Provider,
        min_replicas: int,
        max_replicas: int,
        target_active_connections: int,
    ) -> k8s.autoscaling.v2.HorizontalPodAutoscaler:
        return k8s.autoscaling.v2.HorizontalPodAutoscaler(
            name,
            metadata=k8s.meta.v1.ObjectMetaArgs(name=name, namespace=namespace),
            spec=k8s.autoscaling.v2.HorizontalPodAutoscalerSpecArgs(
                min_replicas=min_replicas,
                max_replicas=max_replicas,
                scale_target_ref=k8s.autoscaling.v2.CrossVersionObjectReferenceArgs(
                    api_version="apps/v1",
                    kind="Deployment",
                    name=deployment_name,
                ),
                metrics=[
                    k8s.autoscaling.v2.MetricSpecArgs(
                        type="Pods",
                        pods=k8s.autoscaling.v2.PodsMetricSourceArgs(
                            metric=k8s.autoscaling.v2.MetricIdentifierArgs(
                                name="pgbouncer_active_connections"
                            ),
                            target=k8s.autoscaling.v2.MetricTargetArgs(
                                type="AverageValue",
                                average_value=f"{target_active_connections}"
                            )
                        )
                    )
                ]
            ),
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)
        )
