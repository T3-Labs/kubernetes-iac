import pulumi
import pulumi_kubernetes as k8s
from pulumi_kubernetes import Provider
from typing import Optional


import pulumi_random as random

class MinioService(pulumi.ComponentResource):
    """
    Deploys a single-node MinIO instance for local object storage (S3 compatible).
    """

    def __init__(
        self,
        resource_name: str,
        kubernetes_provider: Provider,
        namespace: str = "cnpg-database",
        storage_class: str = "local-path",
        storage_size: str = "10Gi",
        secret_name: str = "backup-secret", # Expects ACCESS_KEY_ID and ACCESS_KEY_SECRET keys
        api_domain: Optional[str] = None,
        console_domain: Optional[str] = None,
        opts: Optional[pulumi.ResourceOptions] = None
    ) -> None:
        """
        Deploys MinIO StatefulSet + Service.

        Args:
            resource_name: Unique resource name.
            kubernetes_provider: Pulumi Kubernetes provider.
            namespace: Namespace to deploy into.
            storage_class: StorageClass for persistence.
            storage_size: Size of the volume.
            secret_name: Name of the secret containing credentials.
            opts: Pulumi resource options.
        """
        super().__init__('custom:services:MinioService', resource_name, None, opts)

        labels = {"app": "minio"}

        # Credentials
        access_key = random.RandomPassword(
            f"{resource_name}-access-key",
            length=16,
            special=False,
            opts=pulumi.ResourceOptions(parent=self)
        )
        secret_key = random.RandomPassword(
            f"{resource_name}-secret-key",
            length=32,
            special=False,
            opts=pulumi.ResourceOptions(parent=self)
        )

        creds_secret = k8s.core.v1.Secret(
            f"{resource_name}-secret",
            metadata=k8s.meta.v1.ObjectMetaArgs(
                name=secret_name,
                namespace=namespace,
            ),
            string_data={
                "ACCESS_KEY_ID": access_key.result,
                "ACCESS_KEY_SECRET": secret_key.result,
            },
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)
        )

        # MinIO Service
        service = k8s.core.v1.Service(
            f"{resource_name}-svc",
            metadata=k8s.meta.v1.ObjectMetaArgs(
                name="minio", # Fixed name so internal DNS is predictable: minio.cnpg-database.svc
                namespace=namespace,
                labels=labels,
            ),
            spec=k8s.core.v1.ServiceSpecArgs(
                ports=[
                    k8s.core.v1.ServicePortArgs(port=9000, target_port=9000, name="api"),
                    k8s.core.v1.ServicePortArgs(port=9001, target_port=9001, name="console"),
                ],
                selector=labels,
            ),
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)
        )

        # MinIO StatefulSet
        stateful_set = k8s.apps.v1.StatefulSet(
            f"{resource_name}-sts",
            metadata=k8s.meta.v1.ObjectMetaArgs(
                name="minio",
                namespace=namespace,
                labels=labels,
            ),
            spec=k8s.apps.v1.StatefulSetSpecArgs(
                service_name="minio",
                replicas=1,
                selector=k8s.meta.v1.LabelSelectorArgs(match_labels=labels),
                template=k8s.core.v1.PodTemplateSpecArgs(
                    metadata=k8s.meta.v1.ObjectMetaArgs(labels=labels),
                    spec=k8s.core.v1.PodSpecArgs(
                        containers=[
                            k8s.core.v1.ContainerArgs(
                                name="minio",
                                image="minio/minio:RELEASE.2024-01-18T22-51-28Z", # Pinned version
                                args=["server", "/data", "--console-address", ":9001"],
                                env=[
                                    k8s.core.v1.EnvVarArgs(
                                        name="MINIO_ROOT_USER",
                                        value_from=k8s.core.v1.EnvVarSourceArgs(
                                            secret_key_ref=k8s.core.v1.SecretKeySelectorArgs(
                                                name=secret_name,
                                                key="ACCESS_KEY_ID"
                                            )
                                        )
                                    ),
                                    k8s.core.v1.EnvVarArgs(
                                        name="MINIO_ROOT_PASSWORD",
                                        value_from=k8s.core.v1.EnvVarSourceArgs(
                                            secret_key_ref=k8s.core.v1.SecretKeySelectorArgs(
                                                name=secret_name,
                                                key="ACCESS_KEY_SECRET"
                                            )
                                        )
                                    ),
                                    k8s.core.v1.EnvVarArgs(
                                        name="MINIO_PROMETHEUS_AUTH_TYPE",
                                        value="public"
                                    ),
                                    k8s.core.v1.EnvVarArgs(
                                        name="MINIO_LOG_FORMAT", # Phase 4: Server Logging
                                        value="json"
                                    ),
                                ],
                                ports=[
                                    k8s.core.v1.ContainerPortArgs(container_port=9000),
                                    k8s.core.v1.ContainerPortArgs(container_port=9001),
                                ],
                                volume_mounts=[
                                    k8s.core.v1.VolumeMountArgs(
                                        name="data",
                                        mount_path="/data"
                                    )
                                ],
                                readiness_probe=k8s.core.v1.ProbeArgs(
                                    http_get=k8s.core.v1.HTTPGetActionArgs(path="/minio/health/live", port=9000),
                                    initial_delay_seconds=15, # Phase 6: Increased for on-prem reliability
                                    period_seconds=10,
                                    failure_threshold=5,
                                ),
                                liveness_probe=k8s.core.v1.ProbeArgs( # Added Liveness Probe
                                    http_get=k8s.core.v1.HTTPGetActionArgs(path="/minio/health/live", port=9000),
                                    initial_delay_seconds=30,
                                    period_seconds=30,
                                ),
                            )
                        ],
                    ),
                ),
                volume_claim_templates=[
                    k8s.core.v1.PersistentVolumeClaimArgs(
                        metadata=k8s.meta.v1.ObjectMetaArgs(name="data"),
                        spec=k8s.core.v1.PersistentVolumeClaimSpecArgs(
                            access_modes=["ReadWriteOnce"],
                            storage_class_name=storage_class,
                            resources=k8s.core.v1.ResourceRequirementsArgs(
                                requests={"storage": storage_size}
                            ),
                        ),
                    )
                ],
            ),
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)
        )

        # Ingress (Optional)
        if api_domain and console_domain:
            ingress = k8s.networking.v1.Ingress(
                f"{resource_name}-ingress",
                metadata=k8s.meta.v1.ObjectMetaArgs(
                    name="minio-ingress",
                    namespace=namespace,
                    annotations={
                        "traefik.ingress.kubernetes.io/router.entrypoints": "web",
                        "pulumi.com/skipAwait": "true",
                    }
                ),
                spec=k8s.networking.v1.IngressSpecArgs(
                    ingress_class_name="traefik-ingress-release",
                    rules=[
                        k8s.networking.v1.IngressRuleArgs(
                            host=api_domain,
                            http=k8s.networking.v1.HTTPIngressRuleValueArgs(
                                paths=[
                                    k8s.networking.v1.HTTPIngressPathArgs(
                                        path="/",
                                        path_type="Prefix",
                                        backend=k8s.networking.v1.IngressBackendArgs(
                                            service=k8s.networking.v1.IngressServiceBackendArgs(
                                                name="minio",
                                                port=k8s.networking.v1.ServiceBackendPortArgs(
                                                    number=9000
                                                )
                                            )
                                        )
                                    )
                                ]
                            )
                        ),
                        k8s.networking.v1.IngressRuleArgs(
                            host=console_domain,
                            http=k8s.networking.v1.HTTPIngressRuleValueArgs(
                                paths=[
                                    k8s.networking.v1.HTTPIngressPathArgs(
                                        path="/",
                                        path_type="Prefix",
                                        backend=k8s.networking.v1.IngressBackendArgs(
                                            service=k8s.networking.v1.IngressServiceBackendArgs(
                                                name="minio",
                                                port=k8s.networking.v1.ServiceBackendPortArgs(
                                                    number=9001
                                                )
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

        # Observability (PodMonitor for Prometheus)
        pod_monitor = k8s.apiextensions.CustomResource(
            f"{resource_name}-monitor",
            api_version="monitoring.coreos.com/v1",
            kind="PodMonitor",
            metadata={
                "name": "minio",
                "namespace": namespace,
                "labels": {
                    "app": "minio",
                    "release": "kube-prometheus-stack"
                }
            },
            spec={
                "selector": {
                    "matchLabels": {"app": "minio"}
                },
                "podMetricsEndpoints": [
                    {
                        "port": "api", # Targets port 9000
                        "path": "/minio/v2/metrics/cluster",
                        "interval": "15s",
                        "scheme": "http"
                    }
                ]
            },
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)
        )

        # Alerts (PrometheusRule)
        prometheus_rule = k8s.apiextensions.CustomResource(
            f"{resource_name}-alerts",
            api_version="monitoring.coreos.com/v1",
            kind="PrometheusRule",
            metadata={
                "name": "minio-alerts",
                "namespace": namespace,
                "labels": {"role": "alert-rules"}
            },
            spec={
                "groups": [
                    {
                        "name": "minio.rules",
                        "rules": [
                            {
                                "alert": "MinioInstanceDown",
                                "expr": "up{job=\"minio\"} == 0",
                                "for": "1m",
                                "labels": {"severity": "critical"},
                                "annotations": {
                                    "summary": "MinIO instance {{ $labels.pod }} is down"
                                }
                            },
                            {
                                "alert": "MinioStorageUseHigh",
                                "expr": "(minio_cluster_capacity_usable_total_bytes - minio_cluster_capacity_usable_free_bytes) / minio_cluster_capacity_usable_total_bytes > 0.85",
                                "for": "5m",
                                "labels": {"severity": "warning"},
                                "annotations": {
                                    "summary": "MinIO storage usage > 85%"
                                }
                            },
                            {
                                "alert": "MinioOfflineDrives",
                                "expr": "minio_cluster_drive_offline_total > 0",
                                "for": "1m",
                                "labels": {"severity": "critical"},
                                "annotations": {
                                    "summary": "MinIO has offline drives"
                                }
                            }
                        ]
                    }
                ]
            },
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)
        )

        self.service_url = f"http://minio.{namespace}.svc.cluster.local:9000"
        self.api_url = f"http://{api_domain}" if api_domain else None
        self.console_url = f"http://{console_domain}" if console_domain else None

        self.register_outputs({
            "service_url": self.service_url,
            "api_url": self.api_url,
            "console_url": self.console_url,
            "access_key": access_key.result,
            "secret_key": secret_key.result
            })
