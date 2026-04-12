from typing import Optional

import pulumi
import pulumi_kubernetes as k8s
from pulumi_kubernetes import Provider


class GPUStarvationAlerts(pulumi.ComponentResource):
    """PrometheusRules for GPU starvation detection (saw-tooth, deadlock, PCIe)."""

    def __init__(
        self,
        resource_name: str,
        kubernetes_provider: Provider,
        namespace: str = "monitoring",
        opts: Optional[pulumi.ResourceOptions] = None,
    ) -> None:
        super().__init__("custom:observability:GPUStarvationAlerts", resource_name, None, opts)

        k8s.apiextensions.CustomResource(
            f"{resource_name}-rules",
            api_version="monitoring.coreos.com/v1",
            kind="PrometheusRule",
            metadata={
                "name": "gpu-starvation-rules",
                "namespace": namespace,
                "labels": {"release": "kube-prometheus-stack"},
            },
            spec={
                "groups": [{
                    "name": "gpu-starvation.rules",
                    "rules": [
                        {
                            "alert": "GPUSawToothPattern",
                            "expr": (
                                "stddev_over_time(DCGM_FI_DEV_GPU_UTIL[30s]) > 30 "
                                "and max_over_time(DCGM_FI_DEV_GPU_UTIL[30s]) > 90 "
                                "and min_over_time(DCGM_FI_DEV_GPU_UTIL[30s]) < 10"
                            ),
                            "for": "1m",
                            "labels": {"severity": "warning"},
                            "annotations": {
                                "summary": "GPU saw-tooth pattern on {{ $labels.gpu }}",
                                "description": "Rapid GPU utilization oscillation indicates data starvation.",
                            },
                        },
                        {
                            "alert": "GPUIdleWithMemoryFull",
                            "expr": "(DCGM_FI_DEV_FB_USED / DCGM_FI_DEV_FB_TOTAL) > 0.8 and DCGM_FI_DEV_GPU_UTIL < 20",
                            "for": "2m",
                            "labels": {"severity": "warning"},
                            "annotations": {
                                "summary": "GPU memory full but idle on {{ $labels.gpu }}",
                                "description": "High memory (>80%) with low compute (<20%) — possible deadlock or blocked I/O.",
                            },
                        },
                        {
                            "alert": "GPUPCIeBottleneck",
                            "expr": "rate(DCGM_FI_DEV_PCIE_RX_THROUGHPUT[1m]) < 1000000 and DCGM_FI_DEV_GPU_UTIL > 10",
                            "for": "3m",
                            "labels": {"severity": "info"},
                            "annotations": {
                                "summary": "Low PCIe throughput on active GPU {{ $labels.gpu }}",
                                "description": "GPU active but receiving <1MB/s — check data pipeline.",
                            },
                        },
                        {
                            "alert": "GPUTemperatureHigh",
                            "expr": "DCGM_FI_DEV_GPU_TEMP > 85",
                            "for": "5m",
                            "labels": {"severity": "critical"},
                            "annotations": {
                                "summary": "GPU {{ $labels.gpu }} temperature above 85C",
                            },
                        },
                    ],
                }],
            },
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self),
        )

        self.register_outputs({})
