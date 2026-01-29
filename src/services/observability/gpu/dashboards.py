import pulumi
from pulumi_kubernetes.core.v1 import ConfigMap
from pulumi_kubernetes import Provider
from typing import Optional
import json

class GPUStarvationDashboard(pulumi.ComponentResource):
    """
    Deploys a Grafana Dashboard focused on GPU Starvation detection.
    Features:
    - Saw-tooth pattern visualization
    - Correlation between Memory & Compute
    - PCIe Throughput
    """

    def __init__(
        self,
        resource_name: str,
        kubernetes_provider: Provider,
        namespace: str = "monitoring",
        opts: Optional[pulumi.ResourceOptions] = None
    ) -> None:
        super().__init__('custom:observability:GPUStarvationDashboard', resource_name, None, opts)

        # Dashboard JSON Definition
        # We embed the JSON directly for simplicity in this artifact, 
        # usually this would be loaded from a separate JSON file.
        dashboard_json = {
            "title": "GPU Starvation Analysis",
            "uid": "gpu-starvation",
            "tags": ["gpu", "nvidia", "starvation", "performance"],
            "timezone": "browser",
            "schemaVersion": 30,
            "version": 1,
            "refresh": "5s",
            "panels": [
                # Row 1: High Level Status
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
                
                # Row 2: Starvation Indicators (Saw-tooth)
                {
                    "title": "Saw-tooth Detection (Rapid Fluctuation)",
                    "type": "timeseries",
                    "description": "High frequency oscillation between 0-100% indicates data starvation",
                    "gridPos": {"h": 10, "w": 12, "x": 0, "y": 6},
                    "targets": [
                        {
                            "expr": "DCGM_FI_DEV_GPU_UTIL",
                            "legendFormat": "{{gpu}} - {{pod}}", 
                        }
                    ],
                    "fieldConfig": {
                        "defaults": {
                            "min": 0, 
                            "max": 100,
                            "thresholds": {"mode": "absolute", "steps": [{"value": 0, "color": "green"}, {"value": 80, "color": "red"}]} 
                        }
                    }
                },
                {
                    "title": "GPU Variance (30s Window)",
                    "type": "timeseries",
                    "description": "Standard deviation > 30 indicates saw-tooth pattern",
                    "gridPos": {"h": 10, "w": 12, "x": 12, "y": 6},
                    "targets": [
                        {
                            "expr": "stddev_over_time(DCGM_FI_DEV_GPU_UTIL[30s])",
                            "legendFormat": "{{gpu}} - StdDev"
                        }
                    ]
                },

                # Row 3: Memory vs Compute (Deadlock/Bottleneck)
                {
                    "title": "Memory Used vs Compute Util",
                    "type": "timeseries",
                    "description": "High Memory + Low Compute = Potential Application Deadlock or Data Wait",
                    "gridPos": {"h": 10, "w": 12, "x": 0, "y": 16},
                    "targets": [
                        {"expr": "DCGM_FI_DEV_GPU_UTIL", "legendFormat": "Util %"},
                        {"expr": "(DCGM_FI_DEV_FB_USED / DCGM_FI_DEV_FB_TOTAL) * 100", "legendFormat": "Mem %"}
                    ]
                },

                # Row 4: PCIe Bandwidth
                {
                    "title": "PCIe Throughput (Host to Device)",
                    "type": "timeseries",
                    "description": "Low throughput during compute dips indicates data loader bottleneck",
                    "gridPos": {"h": 8, "w": 12, "x": 0, "y": 26},
                    "targets": [
                        {"expr": "rate(DCGM_FI_DEV_PCIE_RX_THROUGHPUT[1m])", "legendFormat": "RX (Host->GPU)"},
                        {"expr": "rate(DCGM_FI_DEV_PCIE_TX_THROUGHPUT[1m])", "legendFormat": "TX (GPU->Host)"}
                    ],
                    "fieldConfig": {"defaults": {"unit": "Bps"}}
                }
            ]
        }

        self.dashboard = ConfigMap(
            f"{resource_name}-cm",
            metadata={
                "name": "grafana-gpu-starvation-dashboard",
                "namespace": namespace,
                "labels": {
                    "grafana_dashboard": "1", # Label to be picked up by Grafana sidecar
                }
            },
            data={"gpu-starvation.json": json.dumps(dashboard_json)},
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)
        )
