import pulumi
from pulumi_kubernetes import Provider

from src.infrastructure.cluster import Rke2Cluster
from src.services.traefik import TraefikIngress
from src.services.argocd import ArgoCDService
from src.services.metallb import MetalLBService


config = pulumi.Config()


def _validate_private_key(key: str) -> str:
    """Ensure the provided value looks like an SSH private key and not a file path."""
    if not key or "PRIVATE KEY" not in key:
        raise ValueError(
            "ssh_private_key must contain the private key content. "
            "Use: pulumi config set --secret ssh_private_key \"$(cat ~/.ssh/id_rsa)\""
        )
    return key.strip()


install_mode = config.get("install_mode") or "ssh"

if install_mode == "local":
    server_ip = config.get("server_ip") or "127.0.0.1"
    ssh_user = None
    ssh_private_key = None
else:
    server_ip = config.require("server_ip")
    ssh_user = config.require("ssh_user")
    ssh_private_key = config.require_secret("ssh_private_key").apply(_validate_private_key)

network_mode = config.get("network_mode") or "hostnetwork"
metallb_ip_range = config.get("metallb_ip_range")
if metallb_ip_range:
    metallb_ip_range_list = [metallb_ip_range]
else:
    metallb_ip_range_list = []

cluster = Rke2Cluster(
    resource_name="onprem-cluster",
    server_ip=server_ip,
    ssh_user=ssh_user,
    ssh_private_key=ssh_private_key,
    install_mode=install_mode,
)

kubernetes_provider = Provider(
    "k8s-provider",
    kubeconfig=cluster.kubeconfig
)

if network_mode == "metallb":
    if not metallb_ip_range_list:
        raise Exception("network_mode='metallb' requires 'metallb_ip_range' config.")
    
    metallb = MetalLBService(
        resource_name="metallb",
        kubernetes_provider=kubernetes_provider,
        ip_range=metallb_ip_range_list,
        namespace="metallb-system",
        opts=pulumi.ResourceOptions(depends_on=[cluster])
    )

traefik = TraefikIngress(
    resource_name="traefik-ingress",
    kubernetes_provider=kubernetes_provider,
    network_mode=network_mode,
    opts=pulumi.ResourceOptions(depends_on=[cluster])
)

argocd_domain = f"argocd.{server_ip}.nip.io"
if network_mode == "metallb":
    pass

argocd = ArgoCDService(
    resource_name="argocd-gitops",
    kubernetes_provider=kubernetes_provider,
    network_mode=network_mode,
    domain=argocd_domain,
    opts=pulumi.ResourceOptions(depends_on=[cluster, traefik])
)

pulumi.export("kubeconfig", cluster.kubeconfig)
pulumi.export("server_ip", server_ip)
pulumi.export("network_mode", network_mode)
pulumi.export("traefik_dashboard_url", f"http://traefik.{server_ip}.nip.io/dashboard/")
pulumi.export("argocd_url", f"https://{argocd_domain}")
pulumi.export(
    "argocd_admin_password_command",
    pulumi.Output.concat(
        "kubectl -n ",
        argocd.release.namespace,
        " get secret argocd-initial-admin-secret -o jsonpath={.data.password} | base64 -d",
    ),
)

