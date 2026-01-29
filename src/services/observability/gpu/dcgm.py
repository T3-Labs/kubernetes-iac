import pulumi
from pulumi_kubernetes.core.v1 import ConfigMap
from pulumi_kubernetes.apiextensions.CustomResource import CustomResource
from pulumi_kubernetes import Provider
from typing import Optional

class DCGMMonitor(pulumi.ComponentResource):
    """
    Configures observability for the existing DCGM Exporter managed by GPU Operator.
    Creates:
    1. ConfigMap with custom DCGM metrics (starvation focused).
    2. ServiceMonitor to scrape the exporter with high resolution (5s).
    """

    def __init__(
        self,
        resource_name: str,
        kubernetes_provider: Provider,
        namespace: str = "gpu-operator",
        monitoring_namespace: str = "monitoring",
        opts: Optional[pulumi.ResourceOptions] = None
    ) -> None:
        super().__init__('custom:observability:DCGMMonitor', resource_name, None, opts)

        # 1. Custom Metrics ConfigMap
        # Defines which metrics DCGM Exporter collects.
        # Format: CSV-like (Field ID, Label, Type)
        # We include standard metrics + Starvation specific ones.
        dcgm_metrics_csv = """
# Format: <Field Id>, <Label>, <Type>
# GPU Utilization
DCGM_FI_DEV_GPU_UTIL,      gpu_util,              gauge
DCGM_FI_DEV_SM_ACTIVE,     sm_active,             gauge
DCGM_FI_DEV_IDLE_TIME,     idle_time,             gauge

# Memory
DCGM_FI_DEV_FB_FREE,       fb_free,               gauge
DCGM_FI_DEV_FB_USED,       fb_used,               gauge
DCGM_FI_DEV_FB_TOTAL,      fb_total,              gauge
DCGM_FI_DEV_MEM_COPY_UTIL, mem_copy_util,         gauge

# PCIe (Data Starvation indicators)
DCGM_FI_DEV_PCIE_TX_THROUGHPUT, pcie_tx_bytes,    gauge
DCGM_FI_DEV_PCIE_RX_THROUGHPUT, pcie_rx_bytes,    gauge

# Power & Temp (Health)
DCGM_FI_DEV_NB_PSTATES,    pstate,                gauge
DCGM_FI_DEV_POWER_USAGE,   power_usage,           gauge
DCGM_FI_DEV_GPU_TEMP,      gpu_temp,              gauge

# Profiling (Advanced Starvation)
DCGM_FI_PROF_GR_ENGINE_ACTIVE, gr_engine_active,  gauge
DCGM_FI_PROF_SM_ACTIVE,        prof_sm_active,    gauge
DCGM_FI_PROF_SM_OCCUPANCY,     sm_occupancy,      gauge
DCGM_FI_PROF_PIPE_TENSOR_ACTIVE, tensor_active,   gauge
DCGM_FI_PROF_DRAM_ACTIVE,      dram_active,       gauge
"""
        
        self.metrics_config = ConfigMap(
            f"{resource_name}-metrics",
            metadata={
                "name": "dcgm-custom-metrics",
                "namespace": namespace, # Must be in GPU Operator namespace to be mounted
                "labels": {"app": "nvidia-dcgm-exporter"}
            },
            data={"dcgm-metrics.csv": dcgm_metrics_csv.strip()},
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)
        )

        # 2. ServiceMonitor
        # Scrapes the DCGM Exporter service created by GPU Operator
        # We assume the GPU Operator service labels.
        self.service_monitor = CustomResource(
            f"{resource_name}-sm",
            api_version="monitoring.coreos.com/v1",
            kind="ServiceMonitor",
            metadata={
                "name": "dcgm-exporter-monitor",
                "namespace": monitoring_namespace,
                "labels": {
                    "release": "kube-prometheus-stack" # Commonly required for Prometheus Operator to pick it up
                }
            },
            spec={
                "selector": {
                    "matchLabels": {
                        "app.kubernetes.io/name": "dcgm-exporter" # Standard label from GPU Operator chart
                    }
                },
                "namespaceSelector": {
                    "matchNames": [namespace]
                },
                "endpoints": [{
                    "port": "metrics", # Standard port name in chart
                    "interval": "5s",  # High resolution for starvation detection
                    "path": "/metrics"
                }]
            },
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)
        )
        
        self.config_map_name = self.metrics_config.metadata["name"]

        self.register_outputs({
            "config_map_name": self.config_map_name
        })
