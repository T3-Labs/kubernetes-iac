import pulumi
from pulumi_kubernetes import Provider

from src.infrastructure.cluster import Rke2Cluster
from src.services.traefik import TraefikIngress
from src.services.argocd import ArgoCDService


config = pulumi.Config()

server_ip = config.require("server_ip")
ssh_user = config.require("ssh_user")
ssh_private_key = config.require_secret("ssh_private_key")

cluster = Rke2Cluster(
    resource_name="onprem-cluster",
    server_ip=server_ip,
    ssh_user=ssh_user,
    ssh_private_key=ssh_private_key
)

kubernetes_provider = Provider(
    "k8s-provider",
    kubeconfig=cluster.kubeconfig
)

traefik = TraefikIngress(
    resource_name="traefik-ingress",
    kubernetes_provider=kubernetes_provider,
    opts=pulumi.ResourceOptions(depends_on=[cluster])
)

argocd = ArgoCDService(
    resource_name="argocd-gitops",
    kubernetes_provider=kubernetes_provider,
    opts=pulumi.ResourceOptions(depends_on=[cluster])
)

pulumi.export("kubeconfig", cluster.kubeconfig)
pulumi.export("traefik_namespace", traefik.release.namespace)
pulumi.export("argocd_namespace", argocd.release.namespace)
pulumi.export("server_ip", server_ip)
