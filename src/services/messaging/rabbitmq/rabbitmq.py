import pulumi
from pulumi_kubernetes import Provider
from pulumi_kubernetes.yaml.v2 import ConfigFile
from pulumi_kubernetes.apiextensions import CustomResource
from pulumi_kubernetes.core.v1 import ConfigMap, Service, Secret
from pulumi_kubernetes.networking.v1 import Ingress, IngressSpecArgs, IngressRuleArgs, HTTPIngressRuleValueArgs, HTTPIngressPathArgs, IngressBackendArgs, IngressServiceBackendArgs, ServiceBackendPortArgs
from pulumi_kubernetes.meta.v1 import ObjectMetaArgs
from typing import Optional
import json


class RabbitMQOperator(pulumi.ComponentResource):
    """
    Installs the RabbitMQ Cluster Operator from the official manifest.
    """

    def __init__(
        self,
        resource_name: str,
        kubernetes_provider: Provider,
        opts: Optional[pulumi.ResourceOptions] = None
    ) -> None:
        """
        Initializes the RabbitMQ Cluster Operator installation.

        Args:
            resource_name: The unique name for this resource.
            kubernetes_provider: The Pulumi Kubernetes provider instance.
            opts: Additional Pulumi resource options.
        """
        super().__init__('custom:services:RabbitMQOperator', resource_name, None, opts)

        self.manifest = ConfigFile(
            f"{resource_name}-manifest",
            file="https://github.com/rabbitmq/cluster-operator/releases/latest/download/cluster-operator.yml",
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)
        )

        self.register_outputs({})


class RabbitMQCluster(pulumi.ComponentResource):
    """
    Deploys a RabbitMQ cluster using the RabbitMQ Cluster Operator CRD.
    """

    def __init__(
        self,
        resource_name: str,
        kubernetes_provider: Provider,
        namespace: str = "rabbitmq",
        domain: str = "rabbitmq.local",
        image: str = "rabbitmq:4.1.8-management",
        storage_class: str = "local-path",
        storage_size: str = "8Gi",
        replicas: int = 1,
        username: str = "admin",
        password: str = "admin123",
        issuer_name: str = "letsencrypt-production",
        opts: Optional[pulumi.ResourceOptions] = None
    ) -> None:
        """
        Initializes RabbitMQ cluster deployment via Operator CRD.

        Args:
            resource_name: The unique name for this resource.
            kubernetes_provider: The Pulumi Kubernetes provider instance.
            namespace: Kubernetes namespace for the cluster.
            domain: Domain name for RabbitMQ Management Ingress.
            image: RabbitMQ Docker image to use.
            storage_class: StorageClass for persistence.
            storage_size: Size of the persistent volume.
            replicas: Number of RabbitMQ replicas.
            username: RabbitMQ admin username.
            password: RabbitMQ admin password.
            issuer_name: ClusterIssuer name for TLS certificates.
            opts: Additional Pulumi resource options.
        """
        super().__init__('custom:services:RabbitMQCluster', resource_name, None, opts)

        cluster_name = "rabbitmq-cluster"

        from pulumi_kubernetes.core.v1 import Namespace as K8sNamespace
        import base64

        self.namespace_resource = K8sNamespace(
            f"{resource_name}-namespace",
            metadata=ObjectMetaArgs(name=namespace),
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)
        )

        self.credentials_secret = Secret(
            f"{resource_name}-credentials",
            metadata=ObjectMetaArgs(
                name=f"{cluster_name}-default-user",
                namespace=namespace
            ),
            type="Opaque",
            string_data={
                "username": username,
                "password": password,
                "default_user.conf": f"default_user = {username}\ndefault_pass = {password}"
            },
            opts=pulumi.ResourceOptions(
                provider=kubernetes_provider,
                parent=self,
                depends_on=[self.namespace_resource]
            )
        )

        self.cluster = CustomResource(
            f"{resource_name}-cluster",
            api_version="rabbitmq.com/v1beta1",
            kind="RabbitmqCluster",
            metadata=ObjectMetaArgs(
                name=cluster_name,
                namespace=namespace
            ),
            spec={
                "replicas": 3,
                "image": image,
                "resources": {
                    "requests": {
                        "cpu": "100m",
                        "memory": "256Mi"
                    },
                    "limits": {
                        "cpu": "1",
                        "memory": "2Gi"
                    }
                },
                "persistence": {
                    "storageClassName": storage_class,
                    "storage": storage_size
                },
                "service": {
                    "type": "NodePort"
                },
                "override": {
                    "service": {
                        "spec": {
                            "ports": [
                                {
                                    "name": "amqp",
                                    "port": 5672,
                                    "nodePort": 30465,
                                    "protocol": "TCP"
                                },
                                {
                                    "name": "management",
                                    "port": 15672,
                                    "nodePort": 30672,
                                    "protocol": "TCP"
                                }
                            ]
                        }
                    }
                },
                "rabbitmq": {
                    "additionalPlugins": []
                }
            },
            opts=pulumi.ResourceOptions(
                provider=kubernetes_provider,
                parent=self,
                depends_on=[self.credentials_secret]
            )
        )

        self.ingress = Ingress(
            f"{resource_name}-ingress",
            metadata=ObjectMetaArgs(
                name=f"{cluster_name}-ingress",
                namespace=namespace,
                annotations={
                    "traefik.ingress.kubernetes.io/router.entrypoints": "web",
                    "pulumi.com/skipAwait": "true",
                    "cert-manager.io/cluster-issuer": issuer_name
                }
            ),
            spec=IngressSpecArgs(
                ingress_class_name="traefik-ingress-release",
                rules=[
                    IngressRuleArgs(
                        host=domain,
                        http=HTTPIngressRuleValueArgs(
                            paths=[
                                HTTPIngressPathArgs(
                                    path="/",
                                    path_type="Prefix",
                                    backend=IngressBackendArgs(
                                        service=IngressServiceBackendArgs(
                                            name=cluster_name,
                                            port=ServiceBackendPortArgs(number=15672)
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
                name=f"{cluster_name}-monitor",
                namespace=namespace,
                labels={
                    "release": "kube-prometheus-stack"
                }
            ),
            spec={
                "selector": {
                    "matchLabels": {
                        "app.kubernetes.io/name": cluster_name
                    }
                },
                "endpoints": [
                    {
                        "port": "prometheus",
                        "interval": "15s"
                    }
                ],
                "namespaceSelector": {
                    "matchNames": [namespace]
                }
            },
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)
        )

        dashboard_json = self._get_rabbitmq_dashboard_json()
        self.dashboard_configmap = ConfigMap(
            f"{resource_name}-dashboard",
            metadata=ObjectMetaArgs(
                name="rabbitmq-overview-dashboard",
                namespace="monitoring",
                labels={
                    "grafana_dashboard": "1"
                }
            ),
            data={
                "rabbitmq-overview.json": dashboard_json
            },
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)
        )

        self.url = pulumi.Output.from_input(domain).apply(lambda d: f"http://{d}")
        self.amqp_service = pulumi.Output.from_input(f"{cluster_name}.{namespace}.svc.cluster.local")
        self.credentials_secret = pulumi.Output.from_input(f"{cluster_name}-default-user")

        self.register_outputs({
            "management_url": self.url,
            "amqp_service": self.amqp_service,
            "credentials_secret": self.credentials_secret
        })

    def _get_rabbitmq_dashboard_json(self) -> str:
        """
        Returns a simplified RabbitMQ overview dashboard JSON for Grafana.
        """
        dashboard = {
            "annotations": {"list": []},
            "editable": True,
            "fiscalYearStartMonth": 0,
            "graphTooltip": 0,
            "id": None,
            "links": [],
            "liveNow": False,
            "panels": [
                {
                    "datasource": {"type": "prometheus", "uid": "${datasource}"},
                    "fieldConfig": {
                        "defaults": {"unit": "short"},
                        "overrides": []
                    },
                    "gridPos": {"h": 8, "w": 12, "x": 0, "y": 0},
                    "id": 1,
                    "options": {},
                    "targets": [
                        {
                            "expr": "rabbitmq_connections",
                            "legendFormat": "Connections",
                            "refId": "A"
                        }
                    ],
                    "title": "Connections",
                    "type": "stat"
                },
                {
                    "datasource": {"type": "prometheus", "uid": "${datasource}"},
                    "fieldConfig": {
                        "defaults": {"unit": "short"},
                        "overrides": []
                    },
                    "gridPos": {"h": 8, "w": 12, "x": 12, "y": 0},
                    "id": 2,
                    "options": {},
                    "targets": [
                        {
                            "expr": "rabbitmq_queues",
                            "legendFormat": "Queues",
                            "refId": "A"
                        }
                    ],
                    "title": "Queues",
                    "type": "stat"
                },
                {
                    "datasource": {"type": "prometheus", "uid": "${datasource}"},
                    "fieldConfig": {
                        "defaults": {"unit": "short"},
                        "overrides": []
                    },
                    "gridPos": {"h": 8, "w": 24, "x": 0, "y": 8},
                    "id": 3,
                    "options": {"legend": {"displayMode": "list"}},
                    "targets": [
                        {
                            "expr": "rate(rabbitmq_global_messages_received_total[5m])",
                            "legendFormat": "Messages Received/s",
                            "refId": "A"
                        },
                        {
                            "expr": "rate(rabbitmq_global_messages_delivered_total[5m])",
                            "legendFormat": "Messages Delivered/s",
                            "refId": "B"
                        }
                    ],
                    "title": "Message Throughput",
                    "type": "timeseries"
                },
                {
                    "datasource": {"type": "prometheus", "uid": "${datasource}"},
                    "fieldConfig": {
                        "defaults": {"unit": "bytes"},
                        "overrides": []
                    },
                    "gridPos": {"h": 8, "w": 12, "x": 0, "y": 16},
                    "id": 4,
                    "options": {},
                    "targets": [
                        {
                            "expr": "rabbitmq_process_resident_memory_bytes",
                            "legendFormat": "Memory",
                            "refId": "A"
                        }
                    ],
                    "title": "Memory Usage",
                    "type": "stat"
                },
                {
                    "datasource": {"type": "prometheus", "uid": "${datasource}"},
                    "fieldConfig": {
                        "defaults": {"unit": "bytes"},
                        "overrides": []
                    },
                    "gridPos": {"h": 8, "w": 12, "x": 12, "y": 16},
                    "id": 5,
                    "options": {},
                    "targets": [
                        {
                            "expr": "rabbitmq_disk_space_available_bytes",
                            "legendFormat": "Disk Available",
                            "refId": "A"
                        }
                    ],
                    "title": "Disk Space Available",
                    "type": "stat"
                }
            ],
            "refresh": "10s",
            "schemaVersion": 38,
            "style": "dark",
            "tags": ["rabbitmq", "messaging"],
            "templating": {
                "list": [
                    {
                        "current": {"selected": False, "text": "Prometheus", "value": "prometheus"},
                        "hide": 0,
                        "includeAll": False,
                        "label": "Datasource",
                        "multi": False,
                        "name": "datasource",
                        "options": [],
                        "query": "prometheus",
                        "refresh": 1,
                        "regex": "",
                        "skipUrlSync": False,
                        "type": "datasource"
                    }
                ]
            },
            "time": {"from": "now-1h", "to": "now"},
            "timepicker": {},
            "timezone": "",
            "title": "RabbitMQ Overview",
            "uid": "rabbitmq-overview",
            "version": 1,
            "weekStart": ""
        }
        return json.dumps(dashboard, indent=2)
