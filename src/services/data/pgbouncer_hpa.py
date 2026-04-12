from typing import Optional

import pulumi
import pulumi_kubernetes as k8s
from pulumi_kubernetes import Provider


class CnpgPgbouncerHpa(pulumi.ComponentResource):
    """Horizontal Pod Autoscaler for PgBouncer RW/RO deployments."""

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
        opts: Optional[pulumi.ResourceOptions] = None,
    ) -> None:
        super().__init__("custom:services:CnpgPgbouncerHpa", resource_name, None, opts)

        self.rw_hpa = self._make_hpa(
            f"{resource_name}-rw-hpa", rw_deployment, namespace,
            kubernetes_provider, min_replicas, max_replicas, target_active_connections,
        )
        self.ro_hpa = self._make_hpa(
            f"{resource_name}-ro-hpa", ro_deployment, namespace,
            kubernetes_provider, min_replicas, max_replicas, target_active_connections,
        )

        self.register_outputs({
            "rw_hpa": self.rw_hpa.metadata["name"],
            "ro_hpa": self.ro_hpa.metadata["name"],
        })

    def _make_hpa(
        self, name, deployment_name, namespace, provider, min_r, max_r, target,
    ) -> k8s.autoscaling.v2.HorizontalPodAutoscaler:
        return k8s.autoscaling.v2.HorizontalPodAutoscaler(
            name,
            metadata=k8s.meta.v1.ObjectMetaArgs(name=name, namespace=namespace),
            spec=k8s.autoscaling.v2.HorizontalPodAutoscalerSpecArgs(
                min_replicas=min_r,
                max_replicas=max_r,
                scale_target_ref=k8s.autoscaling.v2.CrossVersionObjectReferenceArgs(
                    api_version="apps/v1", kind="Deployment", name=deployment_name,
                ),
                metrics=[
                    k8s.autoscaling.v2.MetricSpecArgs(
                        type="Pods",
                        pods=k8s.autoscaling.v2.PodsMetricSourceArgs(
                            metric=k8s.autoscaling.v2.MetricIdentifierArgs(
                                name="pgbouncer_active_connections"
                            ),
                            target=k8s.autoscaling.v2.MetricTargetArgs(
                                type="AverageValue", average_value=f"{target}"
                            ),
                        ),
                    )
                ],
            ),
            opts=pulumi.ResourceOptions(provider=provider, parent=self),
        )
