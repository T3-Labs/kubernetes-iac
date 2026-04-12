import pulumi
from pulumi_kubernetes.apiextensions.CustomResource import CustomResource
from pulumi_kubernetes import Provider
from typing import Optional

class GPUStarvationAlerts(pulumi.ComponentResource):
    """
    Deploys PrometheusRules for detecting GPU starvation.
    """

    def __init__(
        self,
        resource_name: str,
        kubernetes_provider: Provider,
        namespace: str = "monitoring",
        opts: Optional[pulumi.ResourceOptions] = None
    ) -> None:
        super().__init__('custom:observability:GPUStarvationAlerts', resource_name, None, opts)

        rules = {
            "groups": [
                {
                    "name": "gpu-starvation.rules",
                    "rules": [
                        {
                            "alert": "GPUSawToothPattern",
                            "expr": "stddev_over_time(DCGM_FI_DEV_GPU_UTIL[30s]) > 30 and max_over_time(DCGM_FI_DEV_GPU_UTIL[30s]) > 90 and min_over_time(DCGM_FI_DEV_GPU_UTIL[30s]) < 10",
                            "for": "1m",
                            "labels": {"severity": "warning"},
                            "annotations": {
                                "summary": "GPU Saw-tooth pattern detected on {{ $labels.gpu }}",
                                "description": "GPU usage is oscillating rapidly (saw-tooth), indicating data starvation / batch processing latency."
                            }
                        },
                        {
                            "alert": "GPUIdleWithMemoryFull",
                            "expr": "(DCGM_FI_DEV_FB_USED / DCGM_FI_DEV_FB_TOTAL) > 0.8 and DCGM_FI_DEV_GPU_UTIL < 20",
                            "for": "2m",
                            "labels": {"severity": "warning"},
                            "annotations": {
                                "summary": "GPU Memory Full but Idle on {{ $labels.gpu }}",
                                "description": "High memory usage (>80%) but low compute (<20%), indicating potential application deadlock or blocked I/O."
                            }
                        },
                        {
                            "alert": "GPUPCIeBottleneck",
                            "expr": "rate(DCGM_FI_DEV_PCIE_RX_THROUGHPUT[1m]) < 1000000 and DCGM_FI_DEV_GPU_UTIL > 10",
                            "for": "3m",
                            "labels": {"severity": "info"},
                            "annotations": {
                                "summary": "Low PCIe Throughput on active GPU {{ $labels.gpu }}",
                                "description": "GPU is active but receiving very little data (<1MB/s), check data pipeline throughput."
                            }
                        }
                    ]
                }
            ]
        }

        self.rules = CustomResource(
            f"{resource_name}-rules",
            api_version="monitoring.coreos.com/v1",
            kind="PrometheusRule",
            metadata={
                "name": "gpu-starvation-rules",
                "namespace": namespace,
                "labels": {
                    "release": "kube-prometheus-stack"
                }
            },
            spec=rules,
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)
        )
