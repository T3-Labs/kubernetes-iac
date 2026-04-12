import pulumi
from pulumi_kubernetes.helm.v3 import Release, ReleaseArgs, RepositoryOptsArgs
from pulumi_kubernetes import Provider
from pulumi_kubernetes.apiextensions import CustomResource
from typing import Optional


class CertManagerService(pulumi.ComponentResource):
    """
    Deploys cert-manager and configures Let's Encrypt ClusterIssuers.
    """

    def __init__(
        self,
        resource_name: str,
        kubernetes_provider: Provider,
        email: str,
        environment: str = "production",
        enable_staging: bool = True,
        namespace: str = "cert-manager",
        chart_version: Optional[str] = None,
        opts: Optional[pulumi.ResourceOptions] = None
    ) -> None:
        """
        Initializes cert-manager deployment with ACME issuers.

        Args:
            resource_name: Unique name for this resource.
            kubernetes_provider: Pulumi Kubernetes provider instance.
            email: Email address for Let's Encrypt registration.
            environment: Target environment, either "production" or "staging".
            enable_staging: Whether to create the staging issuer for tests.
            namespace: Kubernetes namespace for cert-manager components.
            chart_version: Optional chart version override.
            opts: Additional Pulumi resource options.
        """
        super().__init__('custom:services:CertManagerService', resource_name, None, opts)

        selected_environment = environment.lower()
        if selected_environment not in {"production", "staging"}:
            raise ValueError("environment must be 'production' or 'staging'")

        release_args = ReleaseArgs(
            chart="cert-manager",
            repository_opts=RepositoryOptsArgs(repo="https://charts.jetstack.io"),
            namespace=namespace,
            create_namespace=True,
            values={
                "installCRDs": True,
                "global": {
                    "leaderElection": {
                        "namespace": namespace
                    }
                }
            },
            timeout=900,
        )

        if chart_version:
            release_args.version = chart_version

        # Explicitly set the release name to avoid random suffixes and ownership conflicts
        release_args.name = f"{resource_name}-chart"

        self.release = Release(
            f"{resource_name}-chart",
            args=release_args,
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)
        )

        production_issuer = self._create_cluster_issuer(
            resource_name=f"{resource_name}-letsencrypt-production",
            name="letsencrypt-production",
            email=email,
            server_url="https://acme-v02.api.letsencrypt.org/directory",
            kubernetes_provider=kubernetes_provider,
            depends_on=[self.release]
        )

        staging_issuer = None
        if enable_staging:
            staging_issuer = self._create_cluster_issuer(
                resource_name=f"{resource_name}-letsencrypt-staging",
                name="letsencrypt-staging",
                email=email,
                server_url="https://acme-staging-v02.api.letsencrypt.org/directory",
                kubernetes_provider=kubernetes_provider,
                depends_on=[self.release]
            )

        active_issuer_name = "letsencrypt-production"
        if selected_environment == "staging" and enable_staging:
            active_issuer_name = "letsencrypt-staging"

        self.active_issuer_name = active_issuer_name
        self.production_issuer_name = "letsencrypt-production"
        self.staging_issuer_name = "letsencrypt-staging" if enable_staging else None

        self.register_outputs({
            "active_issuer_name": self.active_issuer_name,
            "production_issuer_name": self.production_issuer_name,
            "staging_issuer_name": self.staging_issuer_name
        })

    def _create_cluster_issuer(
        self,
        resource_name: str,
        name: str,
        email: str,
        server_url: str,
        kubernetes_provider: Provider,
        depends_on: Optional[list]
    ) -> CustomResource:
        return CustomResource(
            resource_name,
            api_version="cert-manager.io/v1",
            kind="ClusterIssuer",
            metadata={"name": name},
            spec={
                "acme": {
                    "server": server_url,
                    "email": email,
                    "privateKeySecretRef": {"name": f"{name}-private-key"},
                    "solvers": [
                        {
                            "http01": {
                                "ingress": {
                                    "class": "traefik"
                                }
                            }
                        }
                    ],
                }
            },
            opts=pulumi.ResourceOptions(
                provider=kubernetes_provider,
                parent=self,
                depends_on=depends_on
            )
        )
