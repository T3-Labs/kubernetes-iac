import pulumi
from pulumi_kubernetes.helm.v3 import Release, ReleaseArgs, RepositoryOptsArgs
from pulumi_kubernetes import Provider
from typing import Optional, Dict, Any

class StackGresOperator(pulumi.ComponentResource):
    """
    Deploys StackGres Operator using Helm Chart.
    """

    def __init__(
        self,
        resource_name: str,
        kubernetes_provider: Provider,
        namespace: str = "stackgres",
        version: str = "1.18.3", # Updated to support newer K8s versions
        enable_admin_ui: bool = True,
        enable_grafana: bool = True,
        admin_ingress_domain: Optional[str] = None,
        opts: Optional[pulumi.ResourceOptions] = None
    ) -> None:
        super().__init__('custom:services:StackGresOperator', resource_name, None, opts)

        self.namespace = namespace

        default_values = {
            "adminui": {
                "service": {
                    "type": "ClusterIP",
                    # "type": "LoadBalancer" if you want external access directly, 
                    # but we usually use Ingress or PortForward for admin tools
                }
            },
            "grafana": {
                "autoEmbed": enable_grafana,
                "webHost": "kube-prometheus-stack-grafana.monitoring.svc" # Adjust if monitoring stack is external
            }
        }

        self.release = Release(
            f"{resource_name}-release",
            args=ReleaseArgs(
                name="stackgres-operator",
                chart="stackgres-operator",
                version=version,
                repository_opts=RepositoryOptsArgs(
                    repo="https://stackgres.io/downloads/stackgres-k8s/stackgres/helm/"
                ),
                namespace=namespace,
                create_namespace=True,
                values=default_values,
                timeout=600,
            ),
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)
        )

        
        # Expose Admin UI via Ingress if domain is provided
        if admin_ingress_domain:
            from pulumi_kubernetes.networking.v1 import Ingress, IngressSpecArgs, IngressRuleArgs, HTTPIngressRuleValueArgs, HTTPIngressPathArgs, IngressBackendArgs, IngressServiceBackendArgs, ServiceBackendPortArgs
            from pulumi_kubernetes.meta.v1 import ObjectMetaArgs

            self.ingress = Ingress(
                f"{resource_name}-ingress",
                metadata=ObjectMetaArgs(
                    name="stackgres-admin-ingress",
                    namespace=namespace,
                    annotations={
                        "kubernetes.io/ingress.class": "traefik",
                        "cert-manager.io/cluster-issuer": "letsencrypt-production",
                        # StackGres Admin UI runs on HTTPS (443) internally, so we need to tell Traefik to talk HTTPS to the backend
                        "traefik.ingress.kubernetes.io/service.serversscheme": "https"
                    }
                ),
                spec=IngressSpecArgs(
                    rules=[IngressRuleArgs(
                        host=admin_ingress_domain,
                        http=HTTPIngressRuleValueArgs(
                            paths=[HTTPIngressPathArgs(
                                path="/",
                                path_type="Prefix",
                                backend=IngressBackendArgs(
                                    service=IngressServiceBackendArgs(
                                        name="stackgres-restapi",
                                        port=ServiceBackendPortArgs(
                                            number=443
                                        )
                                    )
                                )
                            )]
                        )
                    )],
                    tls=[{
                        "hosts": [admin_ingress_domain],
                        "secretName": "stackgres-admin-tls"
                    }]
                ),
                opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self, depends_on=[self.release])
            )
            self.admin_url = f"https://{admin_ingress_domain}"
        else:
            self.admin_url = None

        self.register_outputs({
            "namespace": namespace,
            "release_name": self.release.name,
            "admin_url": self.admin_url
        })

