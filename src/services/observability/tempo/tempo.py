import pulumi
from pulumi_kubernetes.helm.v3 import Release, ReleaseArgs, RepositoryOptsArgs
from pulumi_kubernetes import Provider
from typing import Optional, Dict, Any


class TempoService(pulumi.ComponentResource):
    """
    Deploys Grafana Tempo (Distributed Tracing Backend).
    """

    def __init__(
        self,
        resource_name: str,
        kubernetes_provider: Provider,
        namespace: str = "monitoring",
        custom_values: Optional[Dict[str, Any]] = None,
        opts: Optional[pulumi.ResourceOptions] = None
    ) -> None:
        super().__init__('custom:services:TempoService', resource_name, None, opts)

        # Basic monolithic configuration for Tempo (simplest for non-S3 setups)
        # In a real prod environment with S3, we would configure backend storage here.
        # For on-prem without S3, we can use local PVCs.
        default_values = {
            # Use chart defaults for image to ensure config compatibility
            # "tempo": {
            #     "repository": "grafana/tempo",
            #     "tag": "latest",
            #     "pullPolicy": "IfNotPresent",
            # },
            "persistence": {
                "enabled": True,
                "size": "10Gi"
            },
            "metricsGenerator": {
                "enabled": True,
                "config": {
                    "storage": {
                        "path": "/var/tempo/wal",
                        "remote_write_flush_deadline": "1m"
                    },
                    "processor": {
                        "span_metrics": {
                            "dimensions": ["http.method", "http.status_code"] # Example dimensions
                        },
                        "service_graphs": {
                            "enabled": True
                        }
                    }
                }
            },
            "tempo": {
                "metricsGenerator": {
                    "enabled": True,
                    # Remove invalid local_span config
                    "storage": {
                        "path": "/var/tempo/wal",
                        "remote_write_flush_deadline": "1m"
                    }
                }
            }
        }

        if custom_values:
            self._deep_update(default_values, custom_values)

        self.release = Release(
            f"{resource_name}-release",
            args=ReleaseArgs(
                name="tempo",
                chart="tempo",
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

        # The internal service URL for Grafana to connect to
        self.service_url = f"http://tempo.{namespace}.svc.cluster.local:3200"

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
