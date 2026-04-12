import os
import pulumi
from pulumi_kubernetes import Provider
import pulumi_command as command

from src.infrastructure.cluster import Rke2Cluster
from src.services.traefik import TraefikIngress
from src.services.metallb import MetalLBService
from src.services.redis import RedisService
from src.services.argocd import ArgoCDService
from src.services.rabbitmq import RabbitMQService
from src.services.cert_manager import CertManagerService
from src.services.cnpg_operator import CnpgOperator
from src.services.postgres_cnpg import CnpgCluster
from src.services.minio_service import MinioService
from src.services.pgbouncer_cnpg import CnpgPgbouncer
from src.services.hpa_pgbouncer import CnpgPgbouncerHpa
from src.services.monitoring_cnpg import CnpgMonitoring
from src.services.monitoring import MonitoringService
from src.services.tempo import TempoService
from src.services.otel_collector import OtelCollectorService
from src.services.loki import LokiService
from src.services.promtail import PromtailService
from src.services.rancher import RancherDashboard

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


def _get_config(key: str, env_var: str, default: str = "") -> str:
    """Read from Pulumi config, then env var, then default."""
    return config.get(key) or os.getenv(env_var) or default


def _get_secret(key: str, env_var: str, default: str = "") -> str:
    """Read secret from Pulumi config (encrypted), then env var, then default."""
    secret = config.get_secret(key)
    if secret:
        return secret
    return os.getenv(env_var) or default


# --- Infrastructure Config ---
install_mode = _get_config("install_mode", "INSTALL_MODE", "ssh")

if install_mode == "local":
    server_ip = _get_config("server_ip", "SERVER_IP", "127.0.0.1")
    ssh_user = None
    ssh_private_key = None
else:
    server_ip = _get_config("server_ip", "SERVER_IP")
    if not server_ip:
        raise ValueError("Missing 'server_ip'. Set it via 'pulumi config set server_ip <ip>' or export SERVER_IP=<ip>")

    ssh_user = _get_config("ssh_user", "SSH_USER")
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

# --- Network Config ---
network_mode = _get_config("network_mode", "NETWORK_MODE", "hostnetwork")
metallb_ip_range = _get_config("metallb_ip_range", "METALLB_IP_RANGE")
letsencrypt_env = _get_config("letsencrypt_env", "LETSENCRYPT_ENV", "production").lower()

# --- CNPG Config ---
cnpg_namespace = _get_config("cnpg_namespace", "CNPG_NAMESPACE", "cnpg-database")
cnpg_storage_class = _get_config("cnpg_storage_class", "CNPG_STORAGE_CLASS", "local-path")
cnpg_volume_size = _get_config("cnpg_volume_size", "CNPG_VOLUME_SIZE", "20Gi")
cnpg_instances = _get_int(_get_config("cnpg_instances", "CNPG_INSTANCES", "2"), 2)
cnpg_pg_version = _get_config("cnpg_pg_version", "CNPG_PG_VERSION", "16")
cnpg_app_user = _get_config("cnpg_app_user", "CNPG_APP_USER", "appuser")
cnpg_app_password = _get_secret("cnpg_app_password", "CNPG_APP_PASSWORD", "apppassword")
cnpg_db_name = _get_config("cnpg_db_name", "CNPG_DB_NAME", "appdb")
cnpg_superuser_password = _get_secret("cnpg_superuser_password", "CNPG_SUPERUSER_PASSWORD", "postgrespassword")
cnpg_pooler_replicas = _get_int(_get_config("cnpg_pooler_replicas", "CNPG_POOLER_REPLICAS", "2"), 2)
cnpg_pooler_max_conn = _get_int(_get_config("cnpg_pooler_max_client_conn", "CNPG_POOLER_MAX_CLIENT_CONN", "5000"), 5000)
cnpg_pooler_default_size = _get_int(_get_config("cnpg_pooler_default_pool_size", "CNPG_POOLER_DEFAULT_POOL_SIZE", "30"), 30)
hpa_target_conns = _get_int(_get_config("cnpg_hpa_target_connections", "CNPG_HPA_TARGET_CONNECTIONS", "250"), 250)
hpa_min_replicas = _get_int(_get_config("cnpg_hpa_min_replicas", "CNPG_HPA_MIN_REPLICAS", "2"), 2)
hpa_max_replicas = _get_int(_get_config("cnpg_hpa_max_replicas", "CNPG_HPA_MAX_REPLICAS", "10"), 10)

# --- Service Credentials (configurable via Pulumi secrets) ---
grafana_admin_password = _get_secret("grafana_admin_password", "GRAFANA_ADMIN_PASSWORD", "adminpassword")
redis_password = _get_secret("redis_password", "REDIS_PASSWORD", "redispassword")
rabbitmq_user = _get_config("rabbitmq_user", "RABBITMQ_USER", "user")
rabbitmq_password = _get_secret("rabbitmq_password", "RABBITMQ_PASSWORD", "password")
rabbitmq_erlang_cookie = _get_secret("rabbitmq_erlang_cookie", "RABBITMQ_ERLANG_COOKIE", "secretcookie")
minio_access_key = _get_secret("minio_access_key", "MINIO_ACCESS_KEY", "minioadmin")
minio_secret_key = _get_secret("minio_secret_key", "MINIO_SECRET_KEY", "minioadmin")
rancher_bootstrap_password = _get_secret("rancher_bootstrap_password", "RANCHER_BOOTSTRAP_PASSWORD", "admin")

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

# --- LEVEL 1: System Layer (Depends on Cluster) ---

kubernetes_provider = Provider(
    "k8s-provider",
    kubeconfig=cluster.kubeconfig,
)

# 1.1 MetalLB (Network Layer)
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

# 1.2 Traefik (Ingress Layer)
traefik = TraefikIngress(
    resource_name="traefik-ingress",
    kubernetes_provider=kubernetes_provider,
    network_mode=network_mode,
    opts=pulumi.ResourceOptions(depends_on=system_layer_deps)
)

# 1.3 Cert Manager (Security Layer)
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


# --- LEVEL 2: Data Layer (Depends on System Layer) ---

# 2.1 Redis
redis_domain = f"redis.{server_ip}.nip.io"
redis = RedisService(
    resource_name="redis-service",
    kubernetes_provider=kubernetes_provider,
    domain=redis_domain,
    issuer_name=cert_manager.active_issuer_name,
    redis_password=redis_password,
    opts=pulumi.ResourceOptions(depends_on=system_ready)
)

# 2.2 RabbitMQ
rabbitmq_domain = f"rabbitmq.{server_ip}.nip.io"
rabbitmq = RabbitMQService(
    resource_name="rabbitmq-service",
    kubernetes_provider=kubernetes_provider,
    domain=rabbitmq_domain,
    issuer_name=cert_manager.active_issuer_name,
    rabbitmq_user=rabbitmq_user,
    rabbitmq_password=rabbitmq_password,
    rabbitmq_erlang_cookie=rabbitmq_erlang_cookie,
    opts=pulumi.ResourceOptions(depends_on=system_ready)
)

# 2.3 CNPG Cluster (Postgres)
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

# 2.3c CNPG Monitoring (Alerts)
cnpg_monitoring = CnpgMonitoring(
    resource_name="cnpg-monitoring",
    kubernetes_provider=kubernetes_provider,
    namespace=cnpg_namespace,
    opts=pulumi.ResourceOptions(depends_on=[cnpg_operator])
)

# 2.4 Monitoring & Observability (Prometheus + Grafana + Tempo + OTel)

# Tempo (Traces)
tempo = TempoService(
    resource_name="tempo",
    kubernetes_provider=kubernetes_provider,
    namespace=cnpg_namespace,
    opts=pulumi.ResourceOptions(depends_on=system_ready)
)

# OTel Collector (Receiver)
otel_collector = OtelCollectorService(
    resource_name="otel-collector",
    kubernetes_provider=kubernetes_provider,
    tempo_endpoint="tempo:4317",
    namespace=cnpg_namespace,
    opts=pulumi.ResourceOptions(depends_on=[tempo])
)

# Loki (Logs)
loki = LokiService(
    resource_name="loki",
    kubernetes_provider=kubernetes_provider,
    namespace=cnpg_namespace,
    opts=pulumi.ResourceOptions(depends_on=system_ready)
)

# Promtail (Log Collector)
promtail = PromtailService(
    resource_name="promtail",
    kubernetes_provider=kubernetes_provider,
    loki_endpoint=loki.service_url,
    namespace=cnpg_namespace,
    opts=pulumi.ResourceOptions(depends_on=[loki])
)

# Grafana + Prometheus
monitoring_domain = f"grafana.{server_ip}.nip.io"
monitoring = MonitoringService(
    resource_name="monitoring-stack",
    kubernetes_provider=kubernetes_provider,
    domain=monitoring_domain,
    issuer_name=cert_manager.active_issuer_name,
    grafana_admin_password=grafana_admin_password,
    tempo_url=tempo.service_url,
    loki_url=loki.service_url,
    opts=pulumi.ResourceOptions(depends_on=[tempo, otel_collector, loki, promtail])
)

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
    minio_access_key=minio_access_key,
    minio_secret_key=minio_secret_key,
    opts=pulumi.ResourceOptions(depends_on=cnpg_dependency)
)

# 2.3b MinIO (Backups)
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


# --- LEVEL 3: Application Layer (Depends on Data/System) ---

# 3.1 PgBouncer (standalone with NodePort access)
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

# 3.2 HPA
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

# 3.3 ArgoCD
argocd_domain = f"argocd.{server_ip}.nip.io"
argocd = ArgoCDService(
    resource_name="argocd-gitops",
    kubernetes_provider=kubernetes_provider,
    network_mode=network_mode,
    domain=argocd_domain,
    issuer_name=cert_manager.active_issuer_name,
    opts=pulumi.ResourceOptions(depends_on=system_ready)
)

# 3.4 Rancher Dashboard
rancher_domain = f"rancher.{server_ip}.nip.io"
rancher = RancherDashboard(
    resource_name="rancher-dashboard",
    kubernetes_provider=kubernetes_provider,
    hostname=rancher_domain,
    bootstrap_password=rancher_bootstrap_password,
    opts=pulumi.ResourceOptions(depends_on=[cert_manager, traefik])
)

# --- EXPORTS ---

pulumi.export("kubeconfig", cluster.kubeconfig)
pulumi.export("server_ip", server_ip)
pulumi.export("network_mode", network_mode)
pulumi.export("letsencrypt_env", letsencrypt_env)
pulumi.export("issuer_active", cert_manager.active_issuer_name)
pulumi.export("issuer_production", cert_manager.production_issuer_name)
pulumi.export("issuer_staging", cert_manager.staging_issuer_name)
pulumi.export("traefik_dashboard_url", f"http://traefik.{server_ip}.nip.io/dashboard/")

pulumi.export("argocd_url", f"http://{argocd_domain}")
pulumi.export(
    "argocd_admin_password_command",
    pulumi.Output.concat(
        "kubectl -n ",
        argocd.release.namespace,
        " get secret argocd-initial-admin-secret -o jsonpath={.data.password} | base64 -d",
    ),
)

pulumi.export("rancher_url", rancher.url)
pulumi.export("rancher_bootstrap_password", rancher_bootstrap_password)

pulumi.export("redis_insight_url", redis.url)
pulumi.export("redis_local_access", f"{server_ip}:30379")

pulumi.export("rabbitmq_management_url", rabbitmq.url)
pulumi.export("rabbitmq_amqp_string", f"amqp://{rabbitmq_user}:{rabbitmq_password}@{server_ip}:30672")

pulumi.export("grafana_url", monitoring.url)
pulumi.export("minio_api_url", minio.api_url)
pulumi.export("minio_console_url", minio.console_url)
pulumi.export("otel_receiver_grpc", f"otel-collector.{cnpg_namespace}.svc:4317")

# PostgreSQL connection info
cnpg_rw_svc = f"pg-cluster-rw.{cnpg_namespace}.svc.cluster.local"
cnpg_ro_svc = f"pg-cluster-ro.{cnpg_namespace}.svc.cluster.local"

pulumi.export("cnpg_rw_service", cnpg_rw_svc)
pulumi.export("cnpg_ro_service", cnpg_ro_svc)
pulumi.export("cnpg_rw_connection_string", f"postgresql://{cnpg_app_user}:{cnpg_app_password}@{cnpg_rw_svc}:5432/{cnpg_db_name}")
pulumi.export("cnpg_ro_connection_string", f"postgresql://{cnpg_app_user}:{cnpg_app_password}@{cnpg_ro_svc}:5432/{cnpg_db_name}")

# External access via PgBouncer NodePort
pulumi.export("pgbouncer_rw_nodeport", f"{server_ip}:30442")
pulumi.export("pgbouncer_ro_nodeport", f"{server_ip}:30443")
pulumi.export("pgbouncer_rw_connection_string", f"postgresql://{cnpg_app_user}:{cnpg_app_password}@{server_ip}:30442/{cnpg_db_name}")
pulumi.export("pgbouncer_ro_connection_string", f"postgresql://{cnpg_app_user}:{cnpg_app_password}@{server_ip}:30443/{cnpg_db_name}")
