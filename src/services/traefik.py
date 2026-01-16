import pulumi
from pulumi_kubernetes.helm.v3 import Release, ReleaseArgs, RepositoryOptsArgs
from pulumi_kubernetes import Provider
from typing import Optional, Dict, Any


class TraefikIngress(pulumi.ComponentResource):
    """
    Deploys Traefik Ingress Controller using Helm Chart with production-ready configuration.
    
    Traefik is a modern HTTP reverse proxy and load balancer that makes 
    deploying microservices easy with automatic service discovery.
    
    Features enabled:
    - HTTP/HTTPS endpoints with automatic redirect
    - Dashboard with access logging
    - Prometheus metrics
    - Access logs
    - High availability ready
    """

    def __init__(
        self,
        resource_name: str,
        kubernetes_provider: Provider,
        namespace: str = "traefik",
        chart_version: Optional[str] = None,
        enable_dashboard: bool = True,
        enable_metrics: bool = True,
        custom_values: Optional[Dict[str, Any]] = None,
        opts: Optional[pulumi.ResourceOptions] = None
    ) -> None:
        """
        Initializes Traefik Ingress Controller deployment.

        Args:
            resource_name: The unique name for this resource.
            kubernetes_provider: The Pulumi Kubernetes provider instance.
            namespace: Kubernetes namespace for Traefik deployment.
            chart_version: Specific Helm chart version to install.
            enable_dashboard: Enable Traefik dashboard (default: True).
            enable_metrics: Enable Prometheus metrics (default: True).
            custom_values: Custom Helm values to override defaults.
            opts: Additional Pulumi resource options.
        """
        super().__init__('custom:services:TraefikIngress', resource_name, None, opts)

        default_values = {
            "deployment": {
                "enabled": True,
                "replicas": 1,
                "podAnnotations": {
                    "prometheus.io/scrape": "true",
                    "prometheus.io/port": "9100"
                }
            },
            "ingressRoute": {
                "dashboard": {
                    "enabled": enable_dashboard,
                    "matchRule": "Host(`traefik.localhost`) || PathPrefix(`/dashboard`) || PathPrefix(`/api`)",
                    "entryPoints": ["web", "websecure"]
                }
            },
            "ports": {
                "web": {
                    "port": 80,
                    "expose": True,
                    "exposedPort": 80,
                    "protocol": "TCP",
                    "redirectTo": {
                        "port": "websecure",
                        "priority": 10
                    }
                },
                "websecure": {
                    "port": 443,
                    "expose": True,
                    "exposedPort": 443,
                    "protocol": "TCP",
                    "http3": {
                        "enabled": False
                    },
                    "tls": {
                        "enabled": True
                    }
                },
                "metrics": {
                    "port": 9100,
                    "expose": False,
                    "exposedPort": 9100,
                    "protocol": "TCP"
                }
            },
            "service": {
                "enabled": True,
                "type": "LoadBalancer",
                "annotations": {},
                "spec": {
                    "externalTrafficPolicy": "Local"
                }
            },
            "logs": {
                "general": {
                    "level": "INFO"
                },
                "access": {
                    "enabled": True,
                    "format": "json",
                    "fields": {
                        "general": {
                            "defaultmode": "keep",
                            "names": {
                                "StartUTC": "drop"
                            }
                        }
                    }
                }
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
            "globalArguments": [
                "--global.checknewversion=false",
                "--global.sendanonymoususage=false"
            ],
            "additionalArguments": [
                "--api.insecure=true",
                "--api.dashboard=true",
                "--providers.kubernetesingress.ingressclass=traefik",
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
                    "publishedService": {
                        "enabled": True
                    }
                }
            },
            "rbac": {
                "enabled": True
            },
            "resources": {
                "requests": {
                    "cpu": "100m",
                    "memory": "128Mi"
                },
                "limits": {
                    "cpu": "500m",
                    "memory": "512Mi"
                }
            }
        }

        if custom_values:
            self._deep_update(default_values, custom_values)

        release_args = ReleaseArgs(
            chart="traefik",
            repository_opts=RepositoryOptsArgs(
                repo="https://traefik.github.io/charts"
            ),
            namespace=namespace,
            create_namespace=True,
            values=default_values,
        )

        if chart_version:
            release_args.version = chart_version

        self.release = Release(
            f"{resource_name}-release",
            args=release_args,
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)
        )

        self.register_outputs({
            'release_name': self.release.name,
            'namespace': namespace,
            'dashboard_enabled': enable_dashboard,
            'metrics_enabled': enable_metrics
        })

    def _deep_update(self, base_dict: Dict, update_dict: Dict) -> Dict:
        """
        Recursively updates nested dictionaries.
        """
        for key, value in update_dict.items():
            if isinstance(value, dict) and key in base_dict and isinstance(base_dict[key], dict):
                self._deep_update(base_dict[key], value)
            else:
                base_dict[key] = value
        return base_dict
