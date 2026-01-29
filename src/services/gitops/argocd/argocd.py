import pulumi
from pulumi_kubernetes.helm.v3 import Release, ReleaseArgs, RepositoryOptsArgs
from pulumi_kubernetes import Provider
from pulumi_kubernetes.core.v1 import Secret
from pulumi_kubernetes.apiextensions import CustomResource
from typing import Optional, Dict, Any, List


class ArgoCDService(pulumi.ComponentResource):
    """
    Deploys ArgoCD using Helm Chart for GitOps continuous delivery.
    
    ArgoCD is a declarative, GitOps continuous delivery tool for Kubernetes.
    """

    def __init__(
        self,
        resource_name: str,
        kubernetes_provider: Provider,
        namespace: str = "argocd",
        chart_version: Optional[str] = None,
        network_mode: str = "hostnetwork",
        domain: str = "argocd.localhost",
        issuer_name: str = "letsencrypt-production",
        custom_values: Optional[Dict[str, Any]] = None,
        repositories: Optional[List[Dict[str, Any]]] = None,
        applications: Optional[List[Dict[str, Any]]] = None,
        opts: Optional[pulumi.ResourceOptions] = None
    ) -> None:
        """
        Initializes ArgoCD deployment.

        Args:
            resource_name: The unique name for this resource.
            kubernetes_provider: The Pulumi Kubernetes provider instance.
            namespace: Kubernetes namespace for ArgoCD deployment.
            chart_version: Specific Helm chart version to install.
            network_mode: Network mode ('hostnetwork' or 'metallb').
            domain: Domain name for Ingress.
            issuer_name: ClusterIssuer name to request TLS certificates.
            custom_values: Custom Helm values to override defaults.
            opts: Additional Pulumi resource options.
        """
        super().__init__('custom:services:ArgoCDService', resource_name, None, opts)

        use_load_balancer = (network_mode == "metallb")
        service_type = "LoadBalancer" if use_load_balancer else "ClusterIP"

        default_values = {
            "global": {
                "image": {},
                "domain": domain
            },
            "server": {
                "service": {
                    "type": service_type,
                    "annotations": {
                        "traefik.ingress.kubernetes.io/service.serversscheme": "http"
                    }
                },
                "extraArgs": [
                    "--insecure"
                ],
                "ingress": {
                    "enabled": True,
                    "ingressClassName": "traefik",
                    "annotations": {
                        "traefik.ingress.kubernetes.io/router.entrypoints": "web",
                        "traefik.ingress.kubernetes.io/service.serversscheme": "http",
                    },
                    "hosts": [domain],
                    "paths": ["/"],
                    "pathType": "Prefix"
                }
            },
            "controller": {
                "replicas": 1
            },
            "repoServer": {
                "replicas": 1
            },
            "applicationSet": {
                "replicas": 1
            }
        }

        if custom_values:
            self._deep_update(default_values, custom_values)

        release_args = ReleaseArgs(
            chart="argo-cd",
            repository_opts=RepositoryOptsArgs(
                repo="https://argoproj.github.io/argo-helm"
            ),
            namespace=namespace,
            create_namespace=True,
            values=default_values,
            timeout=1800,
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

        if repositories:
            for i, repo in enumerate(repositories):
                repo_url = repo.get("url")
                if not repo_url:
                    continue
                
                # Sanitize name
                safe_name = repo_url.split("/")[-1].replace(".git", "").lower()
                
                secret_data = {
                    "type": "git",
                    "url": repo_url,
                }
                
                # Add optional credentials
                for key in ["username", "password", "sshPrivateKey", "tlsClientCertData", "tlsClientKeyData"]:
                    if key in repo:
                        secret_data[key] = repo[key]

                Secret(
                    f"{resource_name}-repo-{safe_name}",
                    metadata={
                        "namespace": namespace,
                        "labels": {
                            "argocd.argoproj.io/secret-type": "repository"
                        }
                    },
                    string_data=secret_data,
                    opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)
                )

        if applications:
            for app in applications:
                app_name = app.get("name")
                if not app_name:
                    continue
                
                # Construct Application manifest
                app_manifest = {
                    "apiVersion": "argoproj.io/v1alpha1",
                    "kind": "Application",
                    "metadata": {
                        "name": app_name,
                        "namespace": namespace,  # Application CRD lives in argocd namespace
                        "finalizers": ["resources-finalizer.argocd.argoproj.io"]
                    },
                    "spec": {
                        "project": app.get("project", "default"),
                        "source": {
                            "repoURL": app.get("repoURL"),
                            "path": app.get("path", "."),
                            "targetRevision": app.get("targetRevision", "HEAD"),
                            "kustomize": app.get("kustomize")
                        },
                        "destination": app.get("destination", {
                            "server": "https://kubernetes.default.svc",
                            "namespace": "default"
                        }),
                        "ignoreDifferences": app.get("ignoreDifferences", []),
                        "syncPolicy": app.get("syncPolicy", {})
                    }
                }
                
                CustomResource(
                    f"{resource_name}-app-{app_name}",
                    api_version="argoproj.io/v1alpha1",
                    kind="Application",
                    metadata=app_manifest["metadata"],
                    spec=app_manifest["spec"],
                    opts=pulumi.ResourceOptions(
                        provider=kubernetes_provider, 
                        parent=self,
                        depends_on=[self.release] # Wait for CRDs
                    )
                )

        self.register_outputs({
            'release_name': self.release.name,
            'namespace': namespace,
            'url': f"http://{domain}"
        })

    def _deep_update(self, base_dict: Dict, update_dict: Dict) -> Dict:
        for key, value in update_dict.items():
            if isinstance(value, dict) and key in base_dict and isinstance(base_dict[key], dict):
                self._deep_update(base_dict[key], value)
            else:
                base_dict[key] = value
        return base_dict

