from typing import Any, Dict, Optional

import pulumi
from pulumi_kubernetes import Provider
from pulumi_kubernetes.helm.v3 import Release, ReleaseArgs, RepositoryOptsArgs


def deep_update(base: Dict[str, Any], updates: Dict[str, Any]) -> Dict[str, Any]:
    """Recursively merge updates into base dict, modifying base in place."""
    for key, value in updates.items():
        if isinstance(value, dict) and key in base and isinstance(base[key], dict):
            deep_update(base[key], value)
        else:
            base[key] = value
    return base


class HelmService(pulumi.ComponentResource):
    """Base class for services deployed via a single Helm release."""

    def __init__(
        self,
        component_type: str,
        resource_name: str,
        kubernetes_provider: Provider,
        chart: str,
        repo: str,
        namespace: str,
        default_values: Dict[str, Any],
        release_name: Optional[str] = None,
        chart_version: Optional[str] = None,
        custom_values: Optional[Dict[str, Any]] = None,
        create_namespace: bool = True,
        timeout: int = 1800,
        skip_await: bool = False,
        opts: Optional[pulumi.ResourceOptions] = None,
    ) -> None:
        super().__init__(component_type, resource_name, None, opts)

        if custom_values:
            deep_update(default_values, custom_values)

        release_args = ReleaseArgs(
            name=release_name or resource_name,
            chart=chart,
            repository_opts=RepositoryOptsArgs(repo=repo),
            namespace=namespace,
            create_namespace=create_namespace,
            values=default_values,
            timeout=timeout,
            skip_await=skip_await,
        )

        if chart_version:
            release_args.version = chart_version

        self.release = Release(
            f"{resource_name}-release",
            args=release_args,
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self),
        )
