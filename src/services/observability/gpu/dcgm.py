from typing import Optional

import pulumi
import pulumi_kubernetes as k8s
from pulumi_kubernetes import Provider

_DCGM_METRICS_CSV = """
# Format: <Field Id>, <Label>, <Type>
DCGM_FI_DEV_GPU_UTIL,      gpu_util,              gauge
DCGM_FI_DEV_SM_ACTIVE,     sm_active,             gauge
DCGM_FI_DEV_IDLE_TIME,     idle_time,             gauge
DCGM_FI_DEV_FB_FREE,       fb_free,               gauge
DCGM_FI_DEV_FB_USED,       fb_used,               gauge
DCGM_FI_DEV_FB_TOTAL,      fb_total,              gauge
DCGM_FI_DEV_MEM_COPY_UTIL, mem_copy_util,         gauge
DCGM_FI_DEV_PCIE_TX_THROUGHPUT, pcie_tx_bytes,    gauge
DCGM_FI_DEV_PCIE_RX_THROUGHPUT, pcie_rx_bytes,    gauge
DCGM_FI_DEV_NB_PSTATES,    pstate,                gauge
DCGM_FI_DEV_POWER_USAGE,   power_usage,           gauge
DCGM_FI_DEV_GPU_TEMP,      gpu_temp,              gauge
DCGM_FI_PROF_GR_ENGINE_ACTIVE, gr_engine_active,  gauge
DCGM_FI_PROF_SM_ACTIVE,        prof_sm_active,    gauge
DCGM_FI_PROF_SM_OCCUPANCY,     sm_occupancy,      gauge
DCGM_FI_PROF_PIPE_TENSOR_ACTIVE, tensor_active,   gauge
DCGM_FI_PROF_DRAM_ACTIVE,      dram_active,       gauge
""".strip()


class DCGMMonitor(pulumi.ComponentResource):
    """Custom DCGM metrics ConfigMap + ServiceMonitor for GPU Operator's exporter."""

    def __init__(
        self,
        resource_name: str,
        kubernetes_provider: Provider,
        namespace: str = "gpu-operator",
        monitoring_namespace: str = "monitoring",
        opts: Optional[pulumi.ResourceOptions] = None,
    ) -> None:
        super().__init__("custom:observability:DCGMMonitor", resource_name, None, opts)
        prov = pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)

        self.metrics_config = k8s.core.v1.ConfigMap(
            f"{resource_name}-metrics",
            metadata={
                "name": "dcgm-custom-metrics",
                "namespace": namespace,
                "labels": {"app": "nvidia-dcgm-exporter"},
            },
            data={"dcgm-metrics.csv": _DCGM_METRICS_CSV},
            opts=prov,
        )

        k8s.apiextensions.CustomResource(
            f"{resource_name}-sm",
            api_version="monitoring.coreos.com/v1",
            kind="ServiceMonitor",
            metadata={
                "name": "dcgm-exporter-monitor",
                "namespace": monitoring_namespace,
                "labels": {"release": "kube-prometheus-stack"},
            },
            spec={
                "selector": {
                    "matchLabels": {"app.kubernetes.io/name": "dcgm-exporter"},
                },
                "namespaceSelector": {"matchNames": [namespace]},
                "endpoints": [{
                    "port": "metrics",
                    "interval": "15s",
                    "path": "/metrics",
                }],
            },
            opts=prov,
        )

        self.register_outputs({})
