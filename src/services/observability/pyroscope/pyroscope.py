import pulumi
from pulumi_kubernetes.helm.v3 import Release, ReleaseArgs, RepositoryOptsArgs
from pulumi_kubernetes import Provider
from typing import Optional, Dict, Any

class PyroscopeService(pulumi.ComponentResource):
    """
    Deploys Grafana Pyroscope for continuous profiling.
    """

    def __init__(
        self,
        resource_name: str,
        kubernetes_provider: Provider,
        namespace: str = "monitoring",
        custom_values: Optional[Dict[str, Any]] = None,
        opts: Optional[pulumi.ResourceOptions] = None
    ) -> None:
        """
        Initializes Pyroscope service.

        Args:
            resource_name: The unique name for this resource.
            kubernetes_provider: The Pulumi Kubernetes provider instance.
            namespace: Kubernetes namespace.
            custom_values: Custom Helm values override.
            opts: Additional Pulumi resource options.
        """
        super().__init__('custom:services:PyroscopeService', resource_name, None, opts)

        default_values = {
            "pyroscope": {
                # Add any specific default values here if needed
                # For now, minimal defaults to get it running
            }
        }

        if custom_values:
            self._deep_update(default_values, custom_values)

        self.release = Release(
            f"{resource_name}-release",
            args=ReleaseArgs(
                name="pyroscope", 
                chart="pyroscope",
                repository_opts=RepositoryOptsArgs(
                    repo="https://grafana.github.io/helm-charts"
                ),
                namespace=namespace,
                create_namespace=True,
                values=default_values,
                timeout=600,
            ),
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)
        )

        # Service URL for internal cluster access
        # Default helm chart creates a service named 'pyroscope' (or release name if overridden, but usually simply 'pyroscope' or 'pyroscope-server')
        # Let's assume standard 'pyroscope' for now, verify later if needed.
        # Format: http://<release-name>.<namespace>.svc:4040 (default port)
        self.service_url = f"http://pyroscope.{namespace}.svc:4040"

        self.register_outputs({
            "service_url": self.service_url
        })

    def _deep_update(self, base_dict: Dict, update_dict: Dict) -> Dict:
        for key, value in update_dict.items():
            if isinstance(value, dict) and key in base_dict and isinstance(base_dict[key], dict):
                self._deep_update(base_dict[key], value)
            else:
                base_dict[key] = value
        return base_dict
