from typing import Any, Dict, Optional

import pulumi
from pulumi_kubernetes import Provider

from src.services.base import HelmService


class GpuOperator(HelmService):
    """NVIDIA GPU Operator — only deployed when GPU nodes are present.

    Installs the full NVIDIA stack: device plugin, DCGM exporter,
    container toolkit, and GPU feature discovery.
    Host driver is assumed pre-installed (driver.enabled=False).
    """

    def __init__(
        self,
        resource_name: str,
        kubernetes_provider: Provider,
        namespace: str = "gpu-operator",
        chart_version: Optional[str] = None,
        custom_values: Optional[Dict[str, Any]] = None,
        opts: Optional[pulumi.ResourceOptions] = None,
    ) -> None:
        super().__init__(
            component_type="custom:services:GpuOperator",
            resource_name=resource_name,
            kubernetes_provider=kubernetes_provider,
            chart="gpu-operator",
            repo="https://helm.ngc.nvidia.com/nvidia",
            namespace=namespace,
            release_name="gpu-operator",
            chart_version=chart_version,
            timeout=600,
            default_values={
                "driver": {"enabled": False},
                "toolkit": {
                    "enabled": True,
                    "env": [
                        {
                            "name": "CONTAINERD_CONFIG",
                            "value": "/var/lib/rancher/rke2/agent/etc/containerd/config.toml",
                        },
                        {
                            "name": "CONTAINERD_SOCKET",
                            "value": "/run/k3s/containerd/containerd.sock",
                        },
                        {"name": "CONTAINERD_RUNTIME_CLASS", "value": "nvidia"},
                        {"name": "CONTAINERD_SET_AS_DEFAULT", "value": "true"},
                    ],
                },
                "devicePlugin": {"enabled": True},
                "dcgmExporter": {"enabled": True},
                "gfd": {"enabled": True},
            },
            custom_values=custom_values,
            opts=opts,
        )

        self.register_outputs({
            "namespace": namespace,
            "release_name": self.release.name,
        })
