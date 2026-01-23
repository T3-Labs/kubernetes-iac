import pulumi
from pulumi_kubernetes.helm.v3 import Release, ReleaseArgs, RepositoryOptsArgs
from pulumi_kubernetes import Provider
from typing import Optional, Dict, Any


class OtelCollectorService(pulumi.ComponentResource):
    """
    Deploys OpenTelemetry Collector to ingest traces/metrics and forward them.
    """

    def __init__(
        self,
        resource_name: str,
        kubernetes_provider: Provider,
        tempo_endpoint: str, # e.g., tempo.monitoring.svc.cluster.local:4317
        namespace: str = "monitoring",
        custom_values: Optional[Dict[str, Any]] = None,
        opts: Optional[pulumi.ResourceOptions] = None
    ) -> None:
        super().__init__('custom:services:OtelCollectorService', resource_name, None, opts)

        # Default configuration: OTLP Receiver -> Batch -> Exporters (Tempo, Prometheus)
        default_values = {
            "mode": "deployment", # Simple gateway mode
            "image": {
                "repository": "otel/opentelemetry-collector-contrib"
            },
            "config": {
                "receivers": {
                    "otlp": {
                        "protocols": {
                            "grpc": {"endpoint": "0.0.0.0:4317"},
                            "http": {"endpoint": "0.0.0.0:4318"}
                        }
                    }
                },
                "processors": {
                    "batch": {}
                },
                "exporters": {
                    "otlp": {
                        "endpoint": tempo_endpoint,
                        "tls": {"insecure": True}
                    },
                    "debug": {
                        "verbosity": "detailed"
                    }
                },
                "service": {
                    "pipelines": {
                        "traces": {
                            "receivers": ["otlp"],
                            "processors": ["batch"],
                            "exporters": ["otlp"]
                        },
                        "metrics": {
                            # For now, we just debug metrics or could send to Prometheus Remote Write if configured
                            "receivers": ["otlp"],
                            "processors": ["batch"],
                            "exporters": ["debug"] 
                        }
                    }
                }
            },
            "service": {
                "enabled": True,
                "type": "ClusterIP"
            }
        }

        if custom_values:
            self._deep_update(default_values, custom_values)

        self.release = Release(
            f"{resource_name}-release",
            args=ReleaseArgs(
                name="otel-collector",
                chart="opentelemetry-collector",
                repository_opts=RepositoryOptsArgs(
                    repo="https://open-telemetry.github.io/opentelemetry-helm-charts"
                ),
                namespace=namespace,
                create_namespace=True,
                values=default_values,
                timeout=300,
            ),
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)
        )

        self.register_outputs({})

    def _deep_update(self, base_dict: Dict, update_dict: Dict) -> Dict:
        for key, value in update_dict.items():
            if isinstance(value, dict) and key in base_dict and isinstance(base_dict[key], dict):
                self._deep_update(base_dict[key], value)
            else:
                base_dict[key] = value
        return base_dict
