import json
from typing import Optional

import pulumi
import pulumi_kubernetes as k8s
from pulumi_kubernetes import Provider

_DASHBOARD = {
    "title": "GPU Starvation Analysis",
    "uid": "gpu-starvation",
    "tags": ["gpu", "nvidia", "starvation", "performance"],
    "timezone": "browser",
    "schemaVersion": 30,
    "version": 1,
    "refresh": "5s",
    "panels": [
        {
            "title": "Cluster GPU Utilization (Avg)",
            "type": "gauge",
            "gridPos": {"h": 6, "w": 4, "x": 0, "y": 0},
            "targets": [{"expr": "avg(DCGM_FI_DEV_GPU_UTIL)", "legendFormat": "Avg Util"}],
        },
        {
            "title": "Total Idle Time (Cluster)",
            "type": "stat",
            "gridPos": {"h": 6, "w": 4, "x": 4, "y": 0},
            "targets": [{"expr": "sum(DCGM_FI_DEV_IDLE_TIME)", "legendFormat": "Total Idle"}],
        },
        {
            "title": "GPU Temperature",
            "type": "gauge",
            "gridPos": {"h": 6, "w": 4, "x": 8, "y": 0},
            "targets": [{"expr": "DCGM_FI_DEV_GPU_TEMP", "legendFormat": "{{ gpu }}"}],
            "fieldConfig": {
                "defaults": {
                    "min": 0, "max": 100, "unit": "celsius",
                    "thresholds": {"mode": "absolute", "steps": [
                        {"value": 0, "color": "green"},
                        {"value": 70, "color": "yellow"},
                        {"value": 85, "color": "red"},
                    ]},
                },
            },
        },
        {
            "title": "Saw-tooth Detection (Rapid Fluctuation)",
            "type": "timeseries",
            "description": "High frequency oscillation between 0-100% indicates data starvation",
            "gridPos": {"h": 10, "w": 12, "x": 0, "y": 6},
            "targets": [{"expr": "DCGM_FI_DEV_GPU_UTIL", "legendFormat": "{{ gpu }} - {{ pod }}"}],
            "fieldConfig": {
                "defaults": {
                    "min": 0, "max": 100,
                    "thresholds": {"mode": "absolute", "steps": [
                        {"value": 0, "color": "green"}, {"value": 80, "color": "red"},
                    ]},
                },
            },
        },
        {
            "title": "GPU Variance (30s Window)",
            "type": "timeseries",
            "description": "StdDev > 30 indicates saw-tooth pattern",
            "gridPos": {"h": 10, "w": 12, "x": 12, "y": 6},
            "targets": [{"expr": "stddev_over_time(DCGM_FI_DEV_GPU_UTIL[30s])", "legendFormat": "{{ gpu }} StdDev"}],
        },
        {
            "title": "Memory Used vs Compute Util",
            "type": "timeseries",
            "description": "High Memory + Low Compute = Potential Deadlock",
            "gridPos": {"h": 10, "w": 12, "x": 0, "y": 16},
            "targets": [
                {"expr": "DCGM_FI_DEV_GPU_UTIL", "legendFormat": "Util %"},
                {"expr": "(DCGM_FI_DEV_FB_USED / DCGM_FI_DEV_FB_TOTAL) * 100", "legendFormat": "Mem %"},
            ],
        },
        {
            "title": "Power Usage",
            "type": "timeseries",
            "gridPos": {"h": 10, "w": 12, "x": 12, "y": 16},
            "targets": [{"expr": "DCGM_FI_DEV_POWER_USAGE", "legendFormat": "{{ gpu }}"}],
            "fieldConfig": {"defaults": {"unit": "watt"}},
        },
        {
            "title": "PCIe Throughput (Host <-> Device)",
            "type": "timeseries",
            "description": "Low throughput during compute dips indicates data loader bottleneck",
            "gridPos": {"h": 8, "w": 24, "x": 0, "y": 26},
            "targets": [
                {"expr": "rate(DCGM_FI_DEV_PCIE_RX_THROUGHPUT[1m])", "legendFormat": "RX (Host->GPU)"},
                {"expr": "rate(DCGM_FI_DEV_PCIE_TX_THROUGHPUT[1m])", "legendFormat": "TX (GPU->Host)"},
            ],
            "fieldConfig": {"defaults": {"unit": "Bps"}},
        },
    ],
}


class GPUStarvationDashboard(pulumi.ComponentResource):
    """Grafana dashboard for GPU starvation detection via sidecar."""

    def __init__(
        self,
        resource_name: str,
        kubernetes_provider: Provider,
        namespace: str = "monitoring",
        opts: Optional[pulumi.ResourceOptions] = None,
    ) -> None:
        super().__init__("custom:observability:GPUStarvationDashboard", resource_name, None, opts)

        k8s.core.v1.ConfigMap(
            f"{resource_name}-cm",
            metadata={
                "name": "grafana-gpu-starvation-dashboard",
                "namespace": namespace,
                "labels": {"grafana_dashboard": "1"},
            },
            data={"gpu-starvation.json": json.dumps(_DASHBOARD)},
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self),
        )

        self.register_outputs({})
