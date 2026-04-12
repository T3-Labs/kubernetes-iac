from typing import Any, Dict, Optional

import pulumi
from pulumi_kubernetes import Provider

from src.services.base import HelmService


class LokiService(HelmService):
    """Grafana Loki log aggregation (single-binary, filesystem storage)."""

    def __init__(
        self,
        resource_name: str,
        kubernetes_provider: Provider,
        namespace: str = "monitoring",
        custom_values: Optional[Dict[str, Any]] = None,
        opts: Optional[pulumi.ResourceOptions] = None,
    ) -> None:
        super().__init__(
            component_type="custom:services:LokiService",
            resource_name=resource_name,
            kubernetes_provider=kubernetes_provider,
            chart="loki",
            repo="https://grafana.github.io/helm-charts",
            namespace=namespace,
            release_name="loki",
            default_values={
                "loki": {
                    "commonConfig": {"replication_factor": 1},
                    "storage": {"type": "filesystem"},
                    "auth_enabled": False,
                    "limits_config": {
                        "retention_period": "168h",
                        "max_query_series": 500,
                    },
                    "compactor": {
                        "retention_enabled": True,
                        "compaction_interval": "10m",
                        "retention_delete_delay": "2h",
                        "retention_delete_worker_count": 150,
                    },
                    "schemaConfig": {
                        "configs": [{
                            "from": "2024-01-01",
                            "store": "tsdb",
                            "object_store": "filesystem",
                            "schema": "v13",
                            "index": {"prefix": "index_", "period": "24h"},
                        }]
                    },
                },
                "deploymentMode": "SingleBinary",
                "singleBinary": {
                    "replicas": 1,
                    "persistence": {
                        "enabled": True, "size": "10Gi", "storageClass": "local-path",
                    },
                },
                "read": {"replicas": 0},
                "write": {"replicas": 0},
                "backend": {"replicas": 0},
                "monitoring": {
                    "selfMonitoring": {"enabled": True, "grafanaAgent": {"installOperator": False}},
                    "lokiCanary": {"enabled": False},
                    "serviceMonitor": {"enabled": True, "labels": {"release": "kube-prometheus-stack"}},
                },
                "test": {"enabled": False},
                "gateway": {"enabled": False},
            },
            custom_values=custom_values,
            skip_await=True,
            opts=opts,
        )

        self.service_url = f"http://loki.{namespace}.svc.cluster.local:3100"
        self.register_outputs({"service_url": self.service_url})
