import os
import pulumi
from pulumi_kubernetes import Provider
import pulumi_command as command

# --- Infrastructure Imports ---
from src.infrastructure.cluster import Rke2Cluster

# --- Service Imports ---
from src.services.networking.traefik.traefik import TraefikIngress
from src.services.networking.metallb.metallb import MetalLBService
from src.services.networking.cert_manager.cert_manager import CertManagerService

from src.services.database.redis.redis import RedisService
from src.services.database.minio.minio_service import MinioService
from src.services.database.postgres.cnpg_operator import CnpgOperator
from src.services.database.postgres.postgres_cnpg import CnpgCluster
from src.services.database.postgres.pgbouncer_cnpg import CnpgPgbouncer
from src.services.database.postgres.hpa_pgbouncer import CnpgPgbouncerHpa

from src.services.observability.monitoring_cnpg.monitoring_cnpg import CnpgMonitoring
from src.services.observability.monitoring.monitoring import MonitoringService
from src.services.observability.tempo.tempo import TempoService
from src.services.observability.otel_collector.otel_collector import OtelCollectorService
from src.services.observability.loki.loki import LokiService
from src.services.observability.promtail.promtail import PromtailService

from src.services.messaging.rabbitmq.rabbitmq import RabbitMQService
from src.services.gitops.argocd.argocd import ArgoCDService

# --- Export Module Imports ---
from src.exports.infrastructure import export_cluster_info, export_cert_manager_info, export_traefik_info
from src.exports.gitops import export_argocd_info
from src.exports.database import export_redis_info, export_minio_info, export_postgres_cluster_info, export_pgbouncer_info
from src.exports.observability import export_monitoring_info, export_otel_info
from src.exports.messaging import export_rabbitmq_info


# --- Configuration ---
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

def _get_int(value: str, default: int) -> int:
    try:
        return int(value)
    except Exception:
        return default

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
letsencrypt_env = (config.get("letsencrypt_env") or os.getenv("LETSENCRYPT_ENV") or "production").lower()

cnpg_namespace = config.get("cnpg_namespace") or os.getenv("CNPG_NAMESPACE") or "cnpg-database"
cnpg_storage_class = config.get("cnpg_storage_class") or os.getenv("CNPG_STORAGE_CLASS") or "local-path"
cnpg_volume_size = config.get("cnpg_volume_size") or os.getenv("CNPG_VOLUME_SIZE") or "20Gi"
cnpg_instances = _get_int(config.get("cnpg_instances") or os.getenv("CNPG_INSTANCES") or "2", 2)
cnpg_pg_version = config.get("cnpg_pg_version") or os.getenv("CNPG_PG_VERSION") or "16"
cnpg_app_user = config.get("cnpg_app_user") or os.getenv("CNPG_APP_USER") or "appuser"
cnpg_app_password = config.get("cnpg_app_password") or os.getenv("CNPG_APP_PASSWORD") or "apppassword"
cnpg_db_name = config.get("cnpg_db_name") or os.getenv("CNPG_DB_NAME") or "appdb"
cnpg_superuser_password = config.get("cnpg_superuser_password") or os.getenv("CNPG_SUPERUSER_PASSWORD") or "postgrespassword"
cnpg_pooler_replicas = _get_int(config.get("cnpg_pooler_replicas") or os.getenv("CNPG_POOLER_REPLICAS") or "2", 2)
cnpg_pooler_max_conn = _get_int(config.get("cnpg_pooler_max_client_conn") or os.getenv("CNPG_POOLER_MAX_CLIENT_CONN") or "5000", 5000)
cnpg_pooler_default_size = _get_int(config.get("cnpg_pooler_default_pool_size") or os.getenv("CNPG_POOLER_DEFAULT_POOL_SIZE") or "30", 30)
hpa_target_conns = _get_int(config.get("cnpg_hpa_target_connections") or os.getenv("CNPG_HPA_TARGET_CONNECTIONS") or "250", 250)
hpa_min_replicas = _get_int(config.get("cnpg_hpa_min_replicas") or os.getenv("CNPG_HPA_MIN_REPLICAS") or "2", 2)
hpa_max_replicas = _get_int(config.get("cnpg_hpa_max_replicas") or os.getenv("CNPG_HPA_MAX_REPLICAS") or "10", 10)

if metallb_ip_range:
    metallb_ip_range_list = [metallb_ip_range]
else:
    metallb_ip_range_list = []


# --- RESOURCES: Cluster & Provider ---
cluster = Rke2Cluster(
    resource_name="onprem-cluster",
    server_ip=server_ip,
    ssh_user=ssh_user,
    ssh_private_key=ssh_private_key,
    install_mode=install_mode,
)

kubernetes_provider = Provider(
    "k8s-provider",
    kubeconfig=cluster.kubeconfig,
)

# --- LEVEL 1: System Layer (Networking & Core) ---

# 1.1 MetalLB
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
    system_layer_deps = [cluster, metallb]
else:
    system_layer_deps = [cluster]

# 1.2 Traefik
traefik = TraefikIngress(
    resource_name="traefik-ingress",
    kubernetes_provider=kubernetes_provider,
    network_mode=network_mode,
    opts=pulumi.ResourceOptions(depends_on=system_layer_deps)
)

# 1.3 Cert Manager
cert_manager = CertManagerService(
    resource_name="cert-manager",
    kubernetes_provider=kubernetes_provider,
    email="andresjc2008@gmail.com",
    environment=letsencrypt_env,
    enable_staging=True,
    opts=pulumi.ResourceOptions(depends_on=[traefik])
)

# 1.4 CNPG Operator
cnpg_operator = CnpgOperator(
    resource_name="cnpg-operator",
    kubernetes_provider=kubernetes_provider,
    opts=pulumi.ResourceOptions(depends_on=[cluster])
)

system_ready = [traefik, cert_manager, cnpg_operator]


# --- LEVEL 2: Data Layer (Databases & Queues) ---

# 2.1 Redis
redis_domain = f"redis.{server_ip}.nip.io"
redis = RedisService(
    resource_name="redis-service",
    kubernetes_provider=kubernetes_provider,
    domain=redis_domain,
    issuer_name=cert_manager.active_issuer_name,
    opts=pulumi.ResourceOptions(depends_on=system_ready)
)

# 2.2 RabbitMQ
rabbitmq_domain = f"rabbitmq.{server_ip}.nip.io"
rabbitmq = RabbitMQService(
    resource_name="rabbitmq-service",
    kubernetes_provider=kubernetes_provider,
    domain=rabbitmq_domain,
    issuer_name=cert_manager.active_issuer_name,
    opts=pulumi.ResourceOptions(depends_on=system_ready)
)

# 2.3 CNPG Cluster
cnpg_dependency = [cnpg_operator.manifest]
if install_mode == "ssh":
    cnpg_ready_check = command.remote.Command(
        "cnpg-ready-check",
        connection=command.remote.ConnectionArgs(
            host=server_ip,
            user=ssh_user,
            private_key=ssh_private_key,
        ),
        create="sudo /bin/bash -c 'KUBECONFIG=/etc/rancher/rke2/rke2.yaml; KUBECTL=/var/lib/rancher/rke2/bin/kubectl; until $KUBECTL get ns cnpg-system --kubeconfig $KUBECONFIG 2>/dev/null; do echo \"Waiting for cnpg-system namespace...\"; sleep 5; done; until $KUBECTL get deployment -n cnpg-system cnpg-controller-manager --kubeconfig $KUBECONFIG 2>/dev/null; do echo \"Waiting for cnpg-controller-manager deployment...\"; sleep 5; done; $KUBECTL rollout status deployment -n cnpg-system cnpg-controller-manager --timeout=300s --kubeconfig $KUBECONFIG && sleep 10'",
        opts=pulumi.ResourceOptions(depends_on=[cnpg_operator.manifest], parent=cnpg_operator)
    )
    cnpg_dependency = [cnpg_ready_check]

cnpg_cluster = CnpgCluster(
    resource_name="cnpg-cluster",
    kubernetes_provider=kubernetes_provider,
    namespace=cnpg_namespace,
    storage_class=cnpg_storage_class,
    volume_size=cnpg_volume_size,
    instances=cnpg_instances,
    postgres_version=cnpg_pg_version,
    database_name=cnpg_db_name,
    app_username=cnpg_app_user,
    app_password=cnpg_app_password,
    superuser_password=cnpg_superuser_password,
    opts=pulumi.ResourceOptions(depends_on=cnpg_dependency)
)

# 2.4 Monitoring (Observability)
cnpg_monitoring = CnpgMonitoring(
    resource_name="cnpg-monitoring",
    kubernetes_provider=kubernetes_provider,
    namespace=cnpg_namespace,
    opts=pulumi.ResourceOptions(depends_on=[cnpg_operator])
)

tempo = TempoService(
    resource_name="tempo",
    kubernetes_provider=kubernetes_provider,
    namespace=cnpg_namespace, 
    opts=pulumi.ResourceOptions(depends_on=system_ready)
)

otel_collector = OtelCollectorService(
    resource_name="otel-collector",
    kubernetes_provider=kubernetes_provider,
    tempo_endpoint="tempo:4317",
    namespace=cnpg_namespace,
    opts=pulumi.ResourceOptions(depends_on=[tempo])
)

loki = LokiService(
    resource_name="loki",
    kubernetes_provider=kubernetes_provider,
    namespace=cnpg_namespace,
    opts=pulumi.ResourceOptions(depends_on=system_ready)
)

promtail = PromtailService(
    resource_name="promtail",
    kubernetes_provider=kubernetes_provider,
    loki_endpoint=loki.service_url,
    namespace=cnpg_namespace,
    opts=pulumi.ResourceOptions(depends_on=[loki])
)

monitoring_domain = f"grafana.{server_ip}.nip.io"
monitoring = MonitoringService(
    resource_name="monitoring-stack",
    kubernetes_provider=kubernetes_provider,
    domain=monitoring_domain,
    issuer_name=cert_manager.active_issuer_name,
    tempo_url=tempo.service_url,
    loki_url=loki.service_url,
    opts=pulumi.ResourceOptions(depends_on=[tempo, otel_collector, loki, promtail])
)

# 2.5 MinIO
minio_api_domain = f"minio.{server_ip}.nip.io"
minio_console_domain = f"minio-console.{server_ip}.nip.io"
minio = MinioService(
    resource_name="minio-backup",
    kubernetes_provider=kubernetes_provider,
    namespace=cnpg_namespace,
    secret_name="backup-secret", 
    api_domain=minio_api_domain,
    console_domain=minio_console_domain,
    opts=pulumi.ResourceOptions(depends_on=[cnpg_cluster]) 
)

data_layer_ready = [redis, rabbitmq, cnpg_cluster]


# --- LEVEL 3: Application Layer (PgBouncer, ArgoCD) ---

# 3.1 PgBouncer
pgbouncer_poolers = CnpgPgbouncer(
    resource_name="cnpg-pgbouncer",
    kubernetes_provider=kubernetes_provider,
    cluster_namespace=cnpg_namespace,
    cluster_name=cnpg_cluster.cluster_name,
    app_secret_name=cnpg_cluster.app_secret_name,
    database_name=cnpg_db_name,
    replicas=cnpg_pooler_replicas,
    max_client_conn=cnpg_pooler_max_conn,
    default_pool_size=cnpg_pooler_default_size,
    rw_node_port=30442,
    ro_node_port=30443,
    opts=pulumi.ResourceOptions(depends_on=[cnpg_cluster])
)

pgbouncer_hpa = CnpgPgbouncerHpa(
    resource_name="cnpg-pgbouncer",
    kubernetes_provider=kubernetes_provider,
    namespace=cnpg_namespace,
    rw_deployment=pgbouncer_poolers.rw_name,
    ro_deployment=pgbouncer_poolers.ro_name,
    min_replicas=hpa_min_replicas,
    max_replicas=hpa_max_replicas,
    target_active_connections=hpa_target_conns,
    opts=pulumi.ResourceOptions(depends_on=[pgbouncer_poolers])
)

# 3.2 ArgoCD
argocd_domain = f"argocd.{server_ip}.nip.io"
argocd = ArgoCDService(
    resource_name="argocd-gitops",
    kubernetes_provider=kubernetes_provider,
    network_mode=network_mode,
    domain=argocd_domain,
    issuer_name=cert_manager.active_issuer_name,
    opts=pulumi.ResourceOptions(depends_on=system_ready)
)


# --- EXPORTS ---

# Infrastructure
export_cluster_info(cluster.kubeconfig, server_ip, network_mode, letsencrypt_env)
export_cert_manager_info(cert_manager.active_issuer_name, cert_manager.production_issuer_name, cert_manager.staging_issuer_name)
export_traefik_info(server_ip)

# GitOps
export_argocd_info(argocd_domain, argocd.release.namespace)

# Database
export_redis_info(redis.url, server_ip)
export_minio_info(minio.api_url, minio.console_url)
export_postgres_cluster_info(cnpg_namespace, cnpg_app_user, cnpg_app_password, cnpg_db_name)
export_pgbouncer_info(server_ip, cnpg_app_user, cnpg_app_password, cnpg_db_name)

# Monitoring
export_monitoring_info(monitoring.url)
export_otel_info(server_ip, cnpg_namespace)

# Messaging
export_rabbitmq_info(rabbitmq.url, server_ip)
