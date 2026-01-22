import pulumi
import pulumi_kubernetes as k8s
from pulumi_kubernetes import Provider
from typing import Optional


class CnpgMonitoring(pulumi.ComponentResource):
    """
    Deploys Monitoring resources for CloudNativePG including PrometheusRules.
    """

    def __init__(
        self,
        resource_name: str,
        kubernetes_provider: Provider,
        namespace: str = "cnpg-database",
        opts: Optional[pulumi.ResourceOptions] = None
    ) -> None:
        """
        Deploys CNPG Monitoring rules.

        Args:
            resource_name: Unique resource name.
            kubernetes_provider: Pulumi Kubernetes provider.
            namespace: Namespace to deploy rules into.
            opts: Pulumi resource options.
        """
        super().__init__('custom:services:CnpgMonitoring', resource_name, None, opts)

        # Default CNPG Alerts
        # Source: https://raw.githubusercontent.com/cloudnative-pg/cloudnative-pg/main/docs/src/samples/monitoring/prometheusrule.yaml
        prometheus_rule = k8s.apiextensions.CustomResource(
            f"{resource_name}-alerts",
            api_version="monitoring.coreos.com/v1",
            kind="PrometheusRule",
            metadata={
                "name": "cnpg-default-alerts",
                "namespace": namespace,
                "labels": {
                    "role": "alert-rules", # Common label for Prometheus operator to pick up
                }
            },
            spec={
                "groups": [
                    {
                        "name": "cnpg",
                        "rules": [
                            {
                                "alert": "PostgreSQLDown",
                                "expr": "pg_up == 0",
                                "for": "1m",
                                "labels": {
                                    "severity": "critical"
                                },
                                "annotations": {
                                    "summary": "PostgreSQL instance {{ $labels.pod }} is down"
                                }
                            },
                            {
                                "alert": "PostgreSQLHighConnections",
                                "expr": "sum(pg_stat_activity_count) by (pod) > 180", # Assuming 200 max_conn
                                "for": "1m",
                                "labels": {
                                    "severity": "warning"
                                },
                                "annotations": {
                                    "summary": "High number of connections on {{ $labels.pod }}"
                                }
                            }
                        ]
                    }
                ]
            },
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)
        )

        self.register_outputs({})
