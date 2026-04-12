from typing import Optional

import pulumi
import pulumi_kubernetes as k8s
from pulumi_kubernetes import Provider


# Minimal CNPG Details dashboard JSON (Grafana sidecar picks it up via label)
_CNPG_DASHBOARD_JSON = r"""{
  "annotations": {"list": [{"builtIn": 1, "datasource": "-- Grafana --", "enable": true, "hide": true, "iconColor": "rgba(0, 211, 255, 1)", "name": "Annotations & Alerts", "target": {"limit": 100, "matchAny": false, "tags": [], "type": "dashboard"}, "type": "dashboard"}]},
  "editable": true, "fiscalYearStartMonth": 0, "graphTooltip": 0, "id": 1, "links": [], "liveNow": false,
  "panels": [{"datasource": {"type": "prometheus", "uid": "${datasource}"}, "fieldConfig": {"defaults": {"color": {"mode": "thresholds"}, "mappings": [], "thresholds": {"mode": "absolute", "steps": [{"color": "green", "value": null}, {"color": "red", "value": 80}]}}, "overrides": []}, "gridPos": {"h": 8, "w": 12, "x": 0, "y": 0}, "id": 2, "options": {"orientation": "auto", "reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": false}, "showThresholdLabels": false, "showThresholdMarkers": true}, "pluginVersion": "10.0.0", "targets": [{"datasource": {"type": "prometheus", "uid": "${datasource}"}, "editorMode": "code", "expr": "cnpg_collector_up{namespace=\"$namespace\", cluster=\"$cluster\"}", "legendFormat": "__auto", "range": true, "refId": "A"}], "title": "CNPG Collector Up", "type": "gauge"}],
  "schemaVersion": 38, "style": "dark", "tags": ["cnpg", "postgresql"],
  "templating": {"list": [
    {"current": {"selected": true, "text": "Prometheus", "value": "Prometheus"}, "hide": 0, "includeAll": false, "label": "Datasource", "multi": false, "name": "datasource", "options": [], "query": "prometheus", "refresh": 1, "regex": "", "skipUrlSync": false, "type": "datasource"},
    {"current": {"selected": false, "text": "cnpg-database", "value": "cnpg-database"}, "datasource": {"type": "prometheus", "uid": "${datasource}"}, "definition": "label_values(cnpg_collector_up, namespace)", "hide": 0, "includeAll": false, "label": "Namespace", "multi": false, "name": "namespace", "options": [], "query": {"query": "label_values(cnpg_collector_up, namespace)", "refId": "StandardVariableQuery"}, "refresh": 1, "regex": "", "skipUrlSync": false, "sort": 1, "type": "query"},
    {"current": {"selected": false, "text": "pg-cluster-primary", "value": "pg-cluster-primary"}, "datasource": {"type": "prometheus", "uid": "${datasource}"}, "definition": "label_values(cnpg_collector_up{namespace=\"$namespace\"}, cluster)", "hide": 0, "includeAll": false, "label": "Cluster", "multi": false, "name": "cluster", "options": [], "query": {"query": "label_values(cnpg_collector_up{namespace=\"$namespace\"}, cluster)", "refId": "StandardVariableQuery"}, "refresh": 1, "regex": "", "skipUrlSync": false, "sort": 1, "type": "query"}
  ]},
  "time": {"from": "now-6h", "to": "now"}, "timepicker": {}, "timezone": "",
  "title": "CloudNativePG Details", "uid": "cnpg-details", "version": 1, "weekStart": ""
}"""


class CnpgMonitoring(pulumi.ComponentResource):
    """PrometheusRule alerts and Grafana dashboard for CloudNativePG."""

    def __init__(
        self,
        resource_name: str,
        kubernetes_provider: Provider,
        namespace: str = "cnpg-database",
        opts: Optional[pulumi.ResourceOptions] = None,
    ) -> None:
        super().__init__("custom:services:CnpgMonitoring", resource_name, None, opts)
        prov = pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)

        k8s.apiextensions.CustomResource(
            f"{resource_name}-alerts",
            api_version="monitoring.coreos.com/v1",
            kind="PrometheusRule",
            metadata={
                "name": "cnpg-default-alerts",
                "namespace": namespace,
                "labels": {"role": "alert-rules"},
            },
            spec={
                "groups": [{
                    "name": "cnpg",
                    "rules": [
                        {
                            "alert": "PostgreSQLDown",
                            "expr": "pg_up == 0", "for": "1m",
                            "labels": {"severity": "critical"},
                            "annotations": {"summary": "PostgreSQL instance {{ $labels.pod }} is down"},
                        },
                        {
                            "alert": "PostgreSQLHighConnections",
                            "expr": "sum(pg_stat_activity_count) by (pod) > 180", "for": "1m",
                            "labels": {"severity": "warning"},
                            "annotations": {"summary": "High number of connections on {{ $labels.pod }}"},
                        },
                    ],
                }],
            },
            opts=prov,
        )

        k8s.core.v1.ConfigMap(
            f"{resource_name}-dashboard",
            metadata={
                "name": "cnpg-grafana-dashboard",
                "namespace": namespace,
                "labels": {"grafana_dashboard": "1"},
            },
            data={"cnpg-details.json": _CNPG_DASHBOARD_JSON},
            opts=prov,
        )

        self.register_outputs({})
