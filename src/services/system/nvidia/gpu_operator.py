import pulumi
from pulumi_kubernetes.helm.v3 import Release, ReleaseArgs, RepositoryOptsArgs
from pulumi_kubernetes import Provider
from typing import Optional, Dict, Any

class GpuOperator(pulumi.ComponentResource):
    """
    Deploys NVIDIA GPU Operator using Helm Chart.
    """

    def __init__(
        self,
        resource_name: str,
        kubernetes_provider: Provider,
        namespace: str = "gpu-operator",
        values: Optional[Dict[str, Any]] = None,
        opts: Optional[pulumi.ResourceOptions] = None
    ) -> None:
        super().__init__('custom:services:GpuOperator', resource_name, None, opts)

        # Default values
        # Since host driver is installed (verified via nvidia-smi), we disable driver installation.
        default_values = {
            "driver": {
                "enabled": False
            },
            "toolkit": {
                "enabled": True,
                "env": [
                    {"name": "CONTAINERD_CONFIG", "value": "/var/lib/rancher/rke2/agent/etc/containerd/config.toml"},
                    {"name": "CONTAINERD_SOCKET", "value": "/run/k3s/containerd/containerd.sock"},
                    {"name": "CONTAINERD_RUNTIME_CLASS", "value": "nvidia"},
                    {"name": "CONTAINERD_SET_AS_DEFAULT", "value": "true"}
                ]
            },
            "devicePlugin": {
                "enabled": True
            },
            "dcgmExporter": {
                "enabled": True
            },
            "gfd": {
                "enabled": True
            }
        }

        if values:
            default_values.update(values)

        self.release = Release(
            f"{resource_name}-release",
            args=ReleaseArgs(
                name="gpu-operator",
                chart="gpu-operator",
                repository_opts=RepositoryOptsArgs(
                    repo="https://helm.ngc.nvidia.com/nvidia"
                ),
                namespace=namespace,
                create_namespace=True,
                values=default_values,
                timeout=600,
            ),
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)
        )

        self.register_outputs({
            "namespace": namespace,
            "release_name": self.release.name
        })
