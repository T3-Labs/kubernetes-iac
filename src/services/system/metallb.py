from typing import List, Optional

import pulumi
from pulumi_kubernetes import Provider
from pulumi_kubernetes.apiextensions import CustomResource

from src.services.base import HelmService


class MetalLBService(HelmService):
    """MetalLB bare-metal load balancer with L2 advertisement."""

    def __init__(
        self,
        resource_name: str,
        kubernetes_provider: Provider,
        ip_range: List[str],
        namespace: str = "metallb-system",
        chart_version: Optional[str] = None,
        opts: Optional[pulumi.ResourceOptions] = None,
    ) -> None:
        super().__init__(
            component_type="custom:services:MetalLBService",
            resource_name=resource_name,
            kubernetes_provider=kubernetes_provider,
            chart="metallb",
            repo="https://metallb.github.io/metallb",
            namespace=namespace,
            default_values={},
            release_name=f"{resource_name}-release",
            chart_version=chart_version,
            opts=opts,
        )

        self.ip_pool = CustomResource(
            f"{resource_name}-ip-pool",
            api_version="metallb.io/v1beta1",
            kind="IPAddressPool",
            metadata={"name": "default-pool", "namespace": namespace},
            spec={"addresses": ip_range},
            opts=pulumi.ResourceOptions(
                provider=kubernetes_provider, parent=self, depends_on=[self.release]
            ),
        )

        self.l2_advertisement = CustomResource(
            f"{resource_name}-l2-advertisement",
            api_version="metallb.io/v1beta1",
            kind="L2Advertisement",
            metadata={"name": "default-l2", "namespace": namespace},
            spec={"ipAddressPools": ["default-pool"]},
            opts=pulumi.ResourceOptions(
                provider=kubernetes_provider, parent=self, depends_on=[self.ip_pool]
            ),
        )

        self.register_outputs({
            "release_name": self.release.name,
            "namespace": namespace,
            "ip_range": ip_range,
        })
