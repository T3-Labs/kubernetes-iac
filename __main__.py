import pulumi
from pulumi_kubernetes import Provider
import os

from src.infrastructure.cluster import Rke2Cluster
from src.services.traefik import TraefikIngress
from src.services.metallb import MetalLBService
from src.services.redis import RedisService
from src.services.argocd import ArgoCDService
from src.services.rabbitmq import RabbitMQService
from src.services.postgres import PostgresService


config = pulumi.Config()


def _validate_private_key(key: str) -> str:
    """Ensure the provided value looks like an SSH private key and not a file path."""
    if not key or "PRIVATE KEY" not in key:
        raise ValueError(
            "ssh_private_key must contain the private key content. "
            "Use: pulumi config set --secret ssh_private_key \"$(cat ~/.ssh/id_rsa)\" "
            "OR export SSH_PRIVATE_KEY=\"$(cat ~/.ssh/id_rsa)\""
        )
    return key.strip()


install_mode = config.get("install_mode") or os.getenv("INSTALL_MODE") or "ssh"

if install_mode == "local":
    server_ip = config.get("server_ip") or os.getenv("SERVER_IP") or "127.0.0.1"
    ssh_user = None
    ssh_private_key = None
else:
    server_ip = config.get("server_ip") or os.getenv("SERVER_IP")
    if not server_ip:
        raise ValueError("Missing 'server_ip'. Set it via 'pulumi config set server_ip <ip>' or export SERVER_IP=<ip>")
        
    ssh_user = config.get("ssh_user") or os.getenv("SSH_USER")
    if not ssh_user:
        raise ValueError("Missing 'ssh_user'. Set it via 'pulumi config set ssh_user <user>' or export SSH_USER=<user>")
    
    # Try getting secret from config first, then env var
    ssh_key_secret = config.get_secret("ssh_private_key")
    if ssh_key_secret:
        ssh_private_key = ssh_key_secret.apply(_validate_private_key)
    else:
        ssh_key_env = os.getenv("SSH_PRIVATE_KEY")
        if not ssh_key_env:
             raise ValueError("Missing 'ssh_private_key'. Set it via 'pulumi config set --secret ssh_private_key ...' or export SSH_PRIVATE_KEY=...")
        ssh_private_key = pulumi.Output.secret(ssh_key_env).apply(_validate_private_key)

network_mode = config.get("network_mode") or os.getenv("NETWORK_MODE") or "hostnetwork"
metallb_ip_range = config.get("metallb_ip_range") or os.getenv("METALLB_IP_RANGE")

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


pulumi.export("kubeconfig", cluster.kubeconfig)
pulumi.export("server_ip", server_ip)
pulumi.export("network_mode", network_mode)
pulumi.export("traefik_dashboard_url", f"http://traefik.{server_ip}.nip.io/dashboard/")

argocd_domain = f"argocd.{server_ip}.nip.io"

argocd = ArgoCDService(
    resource_name="argocd-gitops",
    kubernetes_provider=kubernetes_provider,
    network_mode=network_mode,
    domain=argocd_domain,
    opts=pulumi.ResourceOptions(depends_on=[cluster, traefik])
)

pulumi.export("argocd_url", f"https://{argocd_domain}")
pulumi.export(
    "argocd_admin_password_command",
    pulumi.Output.concat(
        "kubectl -n ",
        argocd.release.namespace,
        " get secret argocd-initial-admin-secret -o jsonpath={.data.password} | base64 -d",
    ),
)

redis_domain = f"redis.{server_ip}.nip.io"

redis = RedisService(
    resource_name="redis-service",
    kubernetes_provider=kubernetes_provider,
    domain=redis_domain,
    opts=pulumi.ResourceOptions(depends_on=[cluster, traefik])
)
pulumi.export("redis_insight_url", redis.url)
pulumi.export("redis_password", "redispassword")
pulumi.export("redis_local_access", f"{server_ip}:30379")

rabbitmq_domain = f"rabbitmq.{server_ip}.nip.io"

rabbitmq = RabbitMQService(
    resource_name="rabbitmq-service",
    kubernetes_provider=kubernetes_provider,
    domain=rabbitmq_domain,
    opts=pulumi.ResourceOptions(depends_on=[cluster, traefik])
)

pulumi.export("rabbitmq_management_url", rabbitmq.url)
pulumi.export("rabbitmq_amqp_string", f"amqp://user:password@{server_ip}:30672")

postgres = PostgresService(
    resource_name="postgres-service",
    kubernetes_provider=kubernetes_provider,
    opts=pulumi.ResourceOptions(depends_on=[cluster])
)

pulumi.export("postgres_direct_connection", f"postgresql://appuser:apppassword@{server_ip}:30432/appdb")
pulumi.export("postgres_pgbouncer_connection", f"postgresql://appuser:apppassword@{server_ip}:30433/appdb")
