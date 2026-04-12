from typing import Any, Dict, Optional

import pulumi
import pulumi_kubernetes as k8s
from pulumi_kubernetes import Provider

from src.services.base import HelmService, deep_update


class TraefikIngress(HelmService):
    """Traefik Ingress Controller with host-network or LoadBalancer support."""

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
        opts: Optional[pulumi.ResourceOptions] = None,
    ) -> None:
        use_host_network = network_mode == "hostnetwork"
        service_type = "ClusterIP" if use_host_network else "LoadBalancer"

        service_block: Dict[str, Any] = {
            "enabled": True,
            "type": service_type,
            "annotations": {},
        }
        if service_type != "ClusterIP":
            service_block["spec"] = {"externalTrafficPolicy": "Local"}

        values: Dict[str, Any] = {
            "deployment": {
                "enabled": True,
                "replicas": 1,
                "hostNetwork": use_host_network,
                "podAnnotations": {
                    "prometheus.io/scrape": "true",
                    "prometheus.io/port": "9101",
                },
            },
            "ingressRoute": {
                "dashboard": {
                    "enabled": enable_dashboard,
                    "matchRule": "Host(`traefik.localhost`) || HostRegexp(`traefik.*`)",
                    "entryPoints": ["web", "websecure"],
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
                    "tls": {"enabled": True},
                },
                "metrics": {
                    "port": 9101,
                    "expose": {"default": False},
                    "exposedPort": 9101,
                    "protocol": "TCP",
                },
                "postgresql": {
                    "port": 35432,
                    "expose": {"default": True},
                    "exposedPort": 35432,
                    "protocol": "TCP",
                },
            },
            "resources": {
                "requests": {"cpu": "100m", "memory": "128Mi"},
                "limits": {"cpu": "500m", "memory": "512Mi"},
            },
            "service": service_block,
            "logs": {
                "general": {"level": "INFO"},
                "access": {"enabled": True, "format": "json"},
            },
            "metrics": {
                "prometheus": {
                    "enabled": enable_metrics,
                    "entryPoint": "metrics",
                    "addEntryPointsLabels": True,
                    "addRoutersLabels": True,
                    "addServicesLabels": True,
                }
            },
            "globalArguments": [
                "--global.checknewversion=false",
                "--global.sendanonymoususage=false",
            ],
            "additionalArguments": [
                "--api.dashboard=true",
                "--providers.kubernetesingress.ingressclass=traefik-ingress-release",
                "--providers.kubernetescrd.allowCrossNamespace=false",
            ],
            "providers": {
                "kubernetesCRD": {
                    "enabled": True,
                    "allowCrossNamespace": True,
                    "allowExternalNameServices": True,
                },
                "kubernetesIngress": {
                    "enabled": True,
                    "allowExternalNameServices": True,
                    "publishedService": {"enabled": True},
                },
            },
        }

        if use_host_network:
            values["ports"]["web"]["hostPort"] = 80
            values["ports"]["websecure"]["hostPort"] = 443
            values["ports"]["postgresql"]["hostPort"] = 35432

        super().__init__(
            component_type="custom:services:TraefikIngress",
            resource_name=resource_name,
            kubernetes_provider=kubernetes_provider,
            chart="traefik",
            repo="https://traefik.github.io/charts",
            namespace=namespace,
            default_values=values,
            release_name=f"{resource_name}-release",
            chart_version=chart_version,
            custom_values=custom_values,
            opts=opts,
        )

        # ServiceMonitor for Prometheus to scrape Traefik metrics
        k8s.apiextensions.CustomResource(
            f"{resource_name}-service-monitor",
            api_version="monitoring.coreos.com/v1",
            kind="ServiceMonitor",
            metadata={
                "name": "traefik-metrics",
                "namespace": namespace,
                "labels": {"release": "kube-prometheus-stack"},
            },
            spec={
                "selector": {"matchLabels": {"app.kubernetes.io/name": "traefik"}},
                "endpoints": [{"port": "metrics", "interval": "15s", "path": "/metrics"}],
            },
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self, depends_on=[self.release]),
        )

        self.register_outputs({
            "release_name": self.release.name,
            "namespace": namespace,
            "network_mode": network_mode,
        })
