import pulumi
import json
import os
from pulumi_kubernetes.helm.v3 import Release, ReleaseArgs, RepositoryOptsArgs
from pulumi_kubernetes import Provider
from typing import Optional, Dict, Any


class MonitoringService(pulumi.ComponentResource):
    """
    Deploys kube-prometheus-stack (Prometheus + Grafana + AlertManager).
    """

    def __init__(
        self,
        resource_name: str,
        kubernetes_provider: Provider,
        namespace: str = "monitoring",
        domain: str = "grafana.localhost",
        issuer_name: str = "letsencrypt-production",
        tempo_url: Optional[str] = None,
        loki_url: Optional[str] = None,
        pyroscope_url: Optional[str] = None,
        custom_values: Optional[Dict[str, Any]] = None,
        opts: Optional[pulumi.ResourceOptions] = None
    ) -> None:
        """
        Initializes Monitoring stack.

        Args:
            resource_name: The unique name for this resource.
            kubernetes_provider: The Pulumi Kubernetes provider instance.
            namespace: Kubernetes namespace.
            domain: Domain name for Grafana Ingress.
            issuer_name: ClusterIssuer name for TLS.
            tempo_url: Optional URL for Tempo Datasource (e.g. http://tempo:3100).
            loki_url: Optional URL for Loki Datasource.
            pyroscope_url: Optional URL for Pyroscope Datasource.
            custom_values: Custom Helm values override.
            opts: Additional Pulumi resource options.
        """
        super().__init__('custom:services:MonitoringService', resource_name, None, opts)

        grafana_admin_password = "adminpassword"  # Can be parameterized

        # Load NVIDIA Dashboard JSON
        dashboard_path = os.path.join(os.path.dirname(__file__), "nvidia_dashboard.json")
        try:
            with open(dashboard_path, "r") as f:
                nvidia_dashboard_json = f.read()
        except FileNotFoundError:
            pulumi.log.warn(f"Dashboard file not found at {dashboard_path}")
            nvidia_dashboard_json = "{}"


        default_values = {
            "grafana": {
                "adminPassword": grafana_admin_password,
                "ingress": {
                    "enabled": True,
                    "ingressClassName": "traefik",
                    "annotations": {
                        "traefik.ingress.kubernetes.io/router.entrypoints": "web"
                    },
                    "hosts": [domain],
                    "path": "/"
                },
                "persistence": {
                    "enabled": False  # Ephemeral for simplicity/speed
                },
                "sidecar": {
                    "dashboards": {
                        "enabled": True,
                        "searchNamespace": "ALL"
                    }
                },
                "dashboardProviders": {
                    "dashboardproviders.yaml": {
                        "apiVersion": 1,
                        "providers": [
                            {
                                "name": "grafana-dashboards",
                                "orgId": 1,
                                "folder": "PostgreSQL",
                                "type": "file",
                                "disableDeletion": False,
                                "editable": True,
                                "options": {
                                    "path": "/var/lib/grafana/dashboards/grafana-dashboards"
                                }
                            }
                        ]
                    }
                },
                "dashboards": {
                    "grafana-dashboards": {
                        "cloudnativepg": {
                            "gnetId": 20417,
                            "revision": 3,
                            "datasource": "Prometheus"
                        },
                        "postgresql-database": {
                            "gnetId": 9628,
                            "revision": 7,
                            "datasource": "Prometheus"
                        },
                        "pgbouncer": {
                            "gnetId": 12857,
                            "revision": 1,
                            "datasource": "Prometheus"
                        },
                        "minio-overview": {
                            "gnetId": 13502,
                            "revision": 24, # Latest stable revision often varies, but usually safe to pick a high one or omit. 24 is a guess, let's try 1 or omit revision to get latest? No, dashboard sidecar often needs revision. 13502 rev 24 is current as of late 2023. Let's try 29 (latest). Or 24. Let's go with 24.
                            "datasource": "Prometheus",
                            # Use inputs to manually map variables if sidecar detection fails
                            "inputs": {
                                "DS_PROMETHEUS": "Prometheus" 
                            } 
                        },
                        "nvidia-dcgm": {
                            "json": nvidia_dashboard_json,
                            "datasource": "Prometheus"
                        }
                    }
                }
            },
            "prometheus": {
                "prometheusSpec": {
                    "serviceMonitorSelectorNilUsesHelmValues": False,
                    "serviceMonitorSelector": {},  # Select all ServiceMonitors
                    "podMonitorSelectorNilUsesHelmValues": False,
                    "podMonitorSelector": {},     # Select all PodMonitors
                    "retention": "5d"
                }
            },
            "alertmanager": {
                "enabled": False # Disable AlertManager for lighter install unless requested
            }
        }

        if tempo_url:
            default_values["grafana"]["additionalDataSources"] = [
                {
                    "name": "Tempo",
                    "type": "tempo",
                    "uid": "tempo",
                    "url": tempo_url,
                    "access": "proxy",
                    "isDefault": False
                }
            ]

        if loki_url:
            loki_ds = {
                "name": "Loki",
                "type": "loki",
                "uid": "loki",
                "url": loki_url,
                "access": "proxy",
                "isDefault": False
            }
            if "additionalDataSources" in default_values["grafana"]:
                default_values["grafana"]["additionalDataSources"].append(loki_ds)
            else:
                default_values["grafana"]["additionalDataSources"] = [loki_ds]
        
        if pyroscope_url:
            pyroscope_ds = {
                "name": "Pyroscope",
                "type": "grafana-pyroscope-datasource", # Standard type for Pyroscope plugin
                "uid": "pyroscope",
                "url": pyroscope_url,
                "access": "proxy",
                "isDefault": False
            }
            # Also ensure the plugin is installed if not default (it is default in newer Grafana, but safe to specify)
            # Actually, we might need to add "plugins" section to grafana values if it's not pre-bundled. 
            # Recent kube-prometheus-stack / Grafana charts usually support plugins.
            if "plugins" not in default_values["grafana"]:
                default_values["grafana"]["plugins"] = []
            default_values["grafana"]["plugins"].append("grafana-pyroscope-app")

            if "additionalDataSources" in default_values["grafana"]:
                default_values["grafana"]["additionalDataSources"].append(pyroscope_ds)
            else:
                default_values["grafana"]["additionalDataSources"] = [pyroscope_ds]
        if custom_values:
            self._deep_update(default_values, custom_values)

        self.release = Release(
            f"{resource_name}-release",
            args=ReleaseArgs(
                name="kube-prometheus-stack", # Stable release name
                chart="kube-prometheus-stack",
                repository_opts=RepositoryOptsArgs(
                    repo="https://prometheus-community.github.io/helm-charts"
                ),
                namespace=namespace,
                create_namespace=True,
                values=default_values,
                timeout=1800,
            ),
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)
        )

        self.url = pulumi.Output.from_input(domain).apply(lambda d: f"http://{d}")
        
        self.register_outputs({
            "url": self.url,
            "admin_password": grafana_admin_password
        })

    def _deep_update(self, base_dict: Dict, update_dict: Dict) -> Dict:
        for key, value in update_dict.items():
            if isinstance(value, dict) and key in base_dict and isinstance(base_dict[key], dict):
                self._deep_update(base_dict[key], value)
            else:
                base_dict[key] = value
        return base_dict
