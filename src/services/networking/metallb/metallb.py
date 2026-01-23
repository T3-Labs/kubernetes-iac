import pulumi
from pulumi_kubernetes.helm.v3 import Release, ReleaseArgs, RepositoryOptsArgs
from pulumi_kubernetes.apiextensions import CustomResource
from pulumi_kubernetes import Provider
from typing import Optional, List


class MetalLBService(pulumi.ComponentResource):
    """
    Deploys MetalLB Load Balancer implementation for bare metal Kubernetes clusters.
    
    This component installs MetalLB using Helm and configures the IPAddressPool
    and L2Advertisement resources.
    """

    def __init__(
        self,
        resource_name: str,
        kubernetes_provider: Provider,
        ip_range: List[str],
        namespace: str = "metallb-system",
        chart_version: Optional[str] = None,
        opts: Optional[pulumi.ResourceOptions] = None
    ) -> None:
        """
        Initializes MetalLB deployment.

        Args:
            resource_name: The unique name for this resource.
            kubernetes_provider: The Pulumi Kubernetes provider instance.
            ip_range: List of IP ranges to use (e.g. ["192.168.1.240-192.168.1.250"]).
            namespace: Kubernetes namespace for MetalLB deployment.
            chart_version: Specific Helm chart version to install.
            opts: Additional Pulumi resource options.
        """
        super().__init__('custom:services:MetalLBService', resource_name, None, opts)

        release_args = ReleaseArgs(
            chart="metallb",
            repository_opts=RepositoryOptsArgs(
                repo="https://metallb.github.io/metallb"
            ),
            namespace=namespace,
            create_namespace=True,
            values={},  # Default values are usually fine
        )

        if chart_version:
            release_args.version = chart_version

        # Explicitly set the release name to avoid random suffixes and ownership conflicts
        release_args.name = f"{resource_name}-release"

        self.release = Release(
            f"{resource_name}-release",
            args=release_args,
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)
        )

        # Configure IPAddressPool
        self.ip_pool = CustomResource(
            f"{resource_name}-ip-pool",
            api_version="metallb.io/v1beta1",
            kind="IPAddressPool",
            metadata={
                "name": "default-pool",
                "namespace": namespace
            },
            spec={
                "addresses": ip_range
            },
            opts=pulumi.ResourceOptions(
                provider=kubernetes_provider, 
                parent=self, 
                depends_on=[self.release]
            )
        )

        # Configure L2Advertisement
        self.l2_advertisement = CustomResource(
            f"{resource_name}-l2-advertisement",
            api_version="metallb.io/v1beta1",
            kind="L2Advertisement",
            metadata={
                "name": "default-l2",
                "namespace": namespace
            },
            spec={
                "ipAddressPools": ["default-pool"]
            },
            opts=pulumi.ResourceOptions(
                provider=kubernetes_provider, 
                parent=self, 
                depends_on=[self.ip_pool]
            )
        )

        self.register_outputs({
            'release_name': self.release.name,
            'namespace': namespace,
            'ip_range': ip_range
        })
