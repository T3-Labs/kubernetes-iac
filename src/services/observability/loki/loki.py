import pulumi
from pulumi_kubernetes.helm.v3 import Release, ReleaseArgs, RepositoryOptsArgs
from pulumi_kubernetes import Provider
from typing import Optional, Dict, Any


class LokiService(pulumi.ComponentResource):
    """
    Deploys Grafana Loki (Log Aggregation System).
    """

    def __init__(
        self,
        resource_name: str,
        kubernetes_provider: Provider,
        namespace: str = "monitoring",
        custom_values: Optional[Dict[str, Any]] = None,
        opts: Optional[pulumi.ResourceOptions] = None
    ) -> None:
        super().__init__('custom:services:LokiService', resource_name, None, opts)

        # Basic Single Binary config (filesystem storage)
        default_values = {
            "loki": {
                "commonConfig": {
                    "replication_factor": 1
                },
                "storage": {
                    "type": "filesystem"
                },
                "auth_enabled": False, # Disable multi-tenancy for simplicity
                "schemaConfig": {
                    "configs": [
                        {
                            "from": "2024-01-01",
                            "store": "tsdb",
                            "object_store": "filesystem",
                            "schema": "v13",
                            "index": {
                                "prefix": "index_",
                                "period": "24h"
                            }
                        }
                    ]
                },
                "limits_config": {
                    "volume_enabled": True
                }
            },
            "deploymentMode": "SingleBinary",
            "singleBinary": {
                "replicas": 1,
                "persistence": {
                    "enabled": True,
                    "size": "10Gi",
                    "storageClass": "local-path"
                }
            },
            # Explicitly disable SimpleScalable targets to avoid conflict
            "read": {"replicas": 0},
            "write": {"replicas": 0},
            "backend": {"replicas": 0},
            # Disable sub-charts we don't need or want to manage separately
            "monitoring": {
                "selfMonitoring": {"enabled": False},
                "lokiCanary": {"enabled": False}
            },
            "test": {"enabled": False},
            "gateway": {"enabled": False}
        }

        if custom_values:
            self._deep_update(default_values, custom_values)

        self.release = Release(
            f"{resource_name}-release",
            args=ReleaseArgs(
                name="loki",
                chart="loki",
                repository_opts=RepositoryOptsArgs(
                    repo="https://grafana.github.io/helm-charts"
                ),
                namespace=namespace,
                create_namespace=True,
                values=default_values,
                timeout=1800,
                skip_await=True,  # Don't wait for full rollout
            ),
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)
        )

        # Service URL for internal access
        self.service_url = f"http://loki.{namespace}.svc.cluster.local:3100"

        self.register_outputs({
            "service_url": self.service_url
        })

    def _deep_update(self, base_dict: Dict, update_dict: Dict) -> Dict:
        for key, value in update_dict.items():
            if isinstance(value, dict) and key in base_dict and isinstance(base_dict[key], dict):
                self._deep_update(base_dict[key], value)
            else:
                base_dict[key] = value
        return base_dict
