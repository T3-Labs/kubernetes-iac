from typing import Any, Dict, Optional

import pulumi
from pulumi_kubernetes import Provider

from src.services.base import HelmService


class MonitoringService(HelmService):
    """kube-prometheus-stack (Prometheus + Grafana) with Tempo/Loki data sources."""

    def __init__(
        self,
        resource_name: str,
        kubernetes_provider: Provider,
        namespace: str = "monitoring",
        domain: str = "grafana.localhost",
        issuer_name: str = "letsencrypt-production",
        grafana_admin_password: str = "adminpassword",
        tempo_url: Optional[str] = None,
        loki_url: Optional[str] = None,
        custom_values: Optional[Dict[str, Any]] = None,
        opts: Optional[pulumi.ResourceOptions] = None,
    ) -> None:
        values: Dict[str, Any] = {
            "grafana": {
                "adminPassword": grafana_admin_password,
                "ingress": {
                    "enabled": True,
                    "ingressClassName": "traefik-ingress-release",
                    "annotations": {
                        "traefik.ingress.kubernetes.io/router.entrypoints": "web",
                    },
                    "hosts": [domain],
                    "path": "/",
                },
                "persistence": {"enabled": True, "size": "5Gi", "storageClassName": "local-path"},
                "sidecar": {
                    "dashboards": {"enabled": True, "searchNamespace": "ALL"},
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
                                },
                            }
                        ],
                    }
                },
                "dashboards": {
                    "grafana-dashboards": {
                        "cloudnativepg": {
                            "gnetId": 20417, "revision": 3,
                            "datasource": "Prometheus",
                        },
                        "postgresql-database": {
                            "gnetId": 9628, "revision": 7,
                            "datasource": "Prometheus",
                        },
                        "pgbouncer": {
                            "gnetId": 12857, "revision": 1,
                            "datasource": "Prometheus",
                        },
                        "minio-overview": {
                            "gnetId": 13502, "revision": 24,
                            "datasource": "Prometheus",
                            "inputs": {"DS_PROMETHEUS": "Prometheus"},
                        },
                        "redis": {
                            "gnetId": 11835, "revision": 1,
                            "datasource": "Prometheus",
                        },
                        "rabbitmq-overview": {
                            "gnetId": 10991, "revision": 11,
                            "datasource": "Prometheus",
                        },
                        "traefik": {
                            "gnetId": 17346, "revision": 9,
                            "datasource": "Prometheus",
                        },
                        "loki-overview": {
                            "gnetId": 13407, "revision": 1,
                            "datasource": "Prometheus",
                        },
                    }
                },
            },
            "prometheus": {
                "prometheusSpec": {
                    "serviceMonitorSelectorNilUsesHelmValues": False,
                    "serviceMonitorSelector": {},
                    "podMonitorSelectorNilUsesHelmValues": False,
                    "podMonitorSelector": {},
                    "retention": "15d",
                    "resources": {
                        "requests": {"cpu": "200m", "memory": "512Mi"},
                        "limits": {"cpu": "1", "memory": "2Gi"},
                    },
                }
            },
            "alertmanager": {
                "enabled": True,
                "alertmanagerSpec": {
                    "resources": {
                        "requests": {"cpu": "50m", "memory": "64Mi"},
                        "limits": {"cpu": "200m", "memory": "256Mi"},
                    },
                },
                "config": {
                    "global": {"resolve_timeout": "5m"},
                    "route": {
                        "group_by": ["alertname", "namespace"],
                        "group_wait": "30s",
                        "group_interval": "5m",
                        "repeat_interval": "4h",
                        "receiver": "default",
                    },
                    "receivers": [
                        {"name": "default"},
                    ],
                },
            },
            "kubeApiServer": {"enabled": True},
            "kubeControllerManager": {"enabled": False},
            "kubeScheduler": {"enabled": False},
            "kubeEtcd": {"enabled": False},
            "nodeExporter": {"enabled": True},
            "prometheus-node-exporter": {
                "resources": {
                    "requests": {"cpu": "50m", "memory": "32Mi"},
                    "limits": {"cpu": "200m", "memory": "64Mi"},
                },
            },
        }

        additional_ds: list[Dict[str, Any]] = []
        if tempo_url:
            additional_ds.append({
                "name": "Tempo", "type": "tempo", "uid": "tempo",
                "url": tempo_url, "access": "proxy", "isDefault": False,
            })
        if loki_url:
            additional_ds.append({
                "name": "Loki", "type": "loki", "uid": "loki",
                "url": loki_url, "access": "proxy", "isDefault": False,
            })
        if additional_ds:
            values["grafana"]["additionalDataSources"] = additional_ds

        super().__init__(
            component_type="custom:services:MonitoringService",
            resource_name=resource_name,
            kubernetes_provider=kubernetes_provider,
            chart="kube-prometheus-stack",
            repo="https://prometheus-community.github.io/helm-charts",
            namespace=namespace,
            release_name="kube-prometheus-stack",
            default_values=values,
            custom_values=custom_values,
            opts=opts,
        )

        self.url = pulumi.Output.from_input(domain).apply(lambda d: f"http://{d}")
        self.register_outputs({"url": self.url})
