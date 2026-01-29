import pulumi
from pulumi_kubernetes.helm.v3 import Release, ReleaseArgs, RepositoryOptsArgs
from pulumi_kubernetes import Provider
from typing import Optional, Dict, Any


class TraefikIngress(pulumi.ComponentResource):
    """
    Deploys Traefik Ingress Controller using Helm Chart with production-ready configuration.
    """

    def __init__(
        self,
        resource_name: str,
        kubernetes_provider: Provider,
        namespace: str = "traefik",
        chart_version: Optional[str] = None,
        enable_dashboard: bool = True,
        enable_metrics: bool = True,
        network_mode: str = "hostnetwork",
        custom_values: Optional[Dict[str, Any]] = None,
        opts: Optional[pulumi.ResourceOptions] = None
    ) -> None:
        super().__init__('custom:services:TraefikIngress', resource_name, None, opts)

        use_host_network = (network_mode == "hostnetwork")
        service_type = "ClusterIP" if use_host_network else "LoadBalancer"

        service_block: Dict[str, Any] = {
            "enabled": True,
            "type": service_type,
            "annotations": {},
        }
        if service_type != "ClusterIP":
            service_block["spec"] = {"externalTrafficPolicy": "Local"}

        default_values = {
            "deployment": {
                "enabled": True,
                "replicas": 1,
                "hostNetwork": use_host_network,
                "podAnnotations": {
                    "prometheus.io/scrape": "true",
                    "prometheus.io/port": "9100"
                }
            },
            "ingressRoute": {
                "dashboard": {
                    "enabled": enable_dashboard,
                    "matchRule": "Host(`traefik.localhost`) || HostRegexp(`traefik.*`)",
                    "entryPoints": ["web", "websecure"]
                }
            },
            "ports": {
                "web": {
                    "port": 80,
                    "expose": {"default": True},
                    "exposedPort": 80,
                    "protocol": "TCP",
                },
                "websecure": {
                    "port": 443,
                    "expose": {"default": True},
                    "exposedPort": 443,
                    "protocol": "TCP",
                    "http3": {"enabled": False},
                    # "tls""tls""tls""t: {"enabled": True}  <-- Removed as per new chart schema
                },
                "metrics": {
                    "port": 9101,
                    "expose": {"default": False},
                    "exposedPort": 9101,
                    "protocol": "TCP"
                },
                "postgresql": {
                    "port": 35432,
                    "expose": {"default": True},
                    "exposedPort": 35432,
                    "protocol": "TCP"
                }
            },
            "service": service_block,
            "logs": {
                "general": {"level": "INFO"},
                "access": {"enabled": True, "format": "json"}
            },
            "metrics": {
                "prometheus": {
                    "enabled": enable_metrics,
                    "entryPoint": "metrics",
                    "addEntryPointsLabels": True,
                    "addRoutersLabels": True,
                    "addServicesLabels": True
                }
            },
            # "globalArguments": [] <-- Removed as per new chart schema
            "additionalArguments": [
                "--global.checknewversion=false",
                "--global.sendanonymoususage=false",
                "--api.insecure=true",
                "--api.dashboard=true",
                "--providers.kubernetesingress.ingressclass=traefik-ingress-release",
                "--providers.kubernetescrd.allowCrossNamespace=true"
            ],
            "providers": {
                "kubernetesCRD": {
                    "enabled": True,
                    "allowCrossNamespace": True,
                    "allowExternalNameServices": True
                },
                "kubernetesIngress": {
                    "enabled": True,
                    "allowExternalNameServices": True,
                    "publishedService": {"enabled": True}
                }
            },
        }

        if use_host_network:
            default_values["ports"]["web"]["hostPort"] = 80
            default_values["ports"]["websecure"]["hostPort"] = 443
            default_values["ports"]["postgresql"]["hostPort"] = 35432


        if custom_values:
            self._deep_update(default_values, custom_values)

        release_args = ReleaseArgs(
            chart="traefik",
            repository_opts=RepositoryOptsArgs(repo="https://traefik.github.io/charts"),
            namespace=namespace,
            create_namespace=True,
            values=default_values,
            timeout=1800,  # Increased timeout to 30m to handle slow startups or image pulls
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

        self.register_outputs({
            'release_name': self.release.name,
            'namespace': namespace,
            'dashboard_enabled': enable_dashboard,
            'metrics_enabled': enable_metrics,
            'network_mode': network_mode
        })

    def _deep_update(self, base_dict: Dict, update_dict: Dict) -> Dict:
        for key, value in update_dict.items():
            if isinstance(value, dict) and key in base_dict and isinstance(base_dict[key], dict):
                self._deep_update(base_dict[key], value)
            else:
                base_dict[key] = value
        return base_dict

