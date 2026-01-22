import pulumi
from pulumi_kubernetes import Provider
from pulumi_kubernetes import yaml as k8s_yaml
from typing import Optional


class CnpgOperator(pulumi.ComponentResource):
    """
    Installs CloudNativePG operator via published manifest.
    """

    def __init__(
        self,
        resource_name: str,
        kubernetes_provider: Provider,
        version: str = "1.28.0",
        namespace: str = "cnpg-system",
        opts: Optional[pulumi.ResourceOptions] = None
    ) -> None:
        """
        Deploys the CNPG operator manifest.

        Args:
            resource_name: Unique resource name.
            kubernetes_provider: Pulumi Kubernetes provider.
            version: CloudNativePG version (e.g., 1.23.0).
            namespace: Namespace where operator components run.
            opts: Pulumi resource options.
        """
        super().__init__('custom:services:CnpgOperator', resource_name, None, opts)

        manifest_url = f"https://github.com/cloudnative-pg/cloudnative-pg/releases/download/v{version}/cnpg-{version}.yaml"

        self.manifest = k8s_yaml.ConfigFile(
            f"{resource_name}-manifest",
            file=manifest_url,
            transformations=[
                lambda obj, opts: obj.setdefault("metadata", {}).setdefault("namespace", namespace)
                if obj.get("kind") == "Namespace" and obj.get("metadata", {}).get("name") == "cnpg-system" else None
            ],
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)
        )

        self.register_outputs({"version": version, "namespace": namespace})
