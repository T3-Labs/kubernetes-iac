import os
import json
import base64
import pulumi
from pulumi_kubernetes import Provider
import pulumi_command as command

# --- Infrastructure Imports ---
from src.infrastructure.cluster import Rke2Cluster

# --- Service Imports ---
from src.services.networking.traefik.traefik import TraefikIngress
from src.services.networking.metallb.metallb import MetalLBService
from src.services.networking.cert_manager.cert_manager import CertManagerService
from src.services.system.nvidia.gpu_operator import GpuOperator

from src.services.database.redis.redis_operator import RedisOperator
from src.services.database.redis.redis_instance import RedisInstance
from src.services.database.minio.minio_service import MinioService

# StackGres Imports
from src.services.database.stackgres.stackgres_operator import StackGresOperator
from src.services.database.stackgres.stackgres_cluster import StackGresCluster

from src.services.observability.monitoring.monitoring import MonitoringService
from src.services.observability.tempo.tempo import TempoService
from src.services.observability.otel_collector.otel_collector import OtelCollectorService
from src.services.observability.loki.loki import LokiService
from src.services.observability.promtail.promtail import PromtailService

# GPU Starvation Observability
from src.services.observability.gpu.dcgm import DCGMMonitor
from src.services.observability.gpu.dashboards import GPUStarvationDashboard
from src.services.observability.gpu.alerts import GPUStarvationAlerts
from src.services.observability.pyroscope.pyroscope import PyroscopeService

from src.services.messaging.rabbitmq.rabbitmq import RabbitMQOperator, RabbitMQCluster
from src.services.gitops.argocd.argocd import ArgoCDService

# --- Export Module Imports ---
from src.exports.infrastructure import export_cluster_info, export_cert_manager_info, export_traefik_info
from src.exports.gitops import export_argocd_info
from src.exports.database import export_redis_info, export_minio_info, export_postgres_cluster_info
from src.exports.observability import export_monitoring_info, export_otel_info, export_pyroscope_info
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
    ssh_passphrase = None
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

    ssh_passphrase = config.get_secret("ssh_passphrase")
    if not ssh_passphrase:
        ssh_passphrase = os.getenv("SSH_PASSPHRASE")

network_mode = config.get("network_mode") or os.getenv("NETWORK_MODE") or "hostnetwork"
metallb_ip_range = config.get("metallb_ip_range") or os.getenv("METALLB_IP_RANGE")
letsencrypt_env = (config.get("letsencrypt_env") or os.getenv("LETSENCRYPT_ENV") or "production").lower()

stackgres_namespace = "stackgres" # Default namespace for StackGres
pg_cluster_namespace = "my-database"
pg_storage_class = config.get("pg_storage_class") or "local-path"
pg_volume_size = config.get("pg_volume_size") or "20Gi"
pg_instances = _get_int(config.get("pg_instances") or "2", 2)
pg_version = config.get("pg_version") or "16"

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
    ssh_passphrase=ssh_passphrase,
    install_mode=install_mode,
)

kubernetes_provider = Provider(
    "k8s-provider",
    kubeconfig=cluster.kubeconfig,
)

# --- LEVEL 1: System Layer (Networking & Core) ---

# 1.0 Storage (Local Path Provisioner - Required for PVCs)
from src.infrastructure.storage import LocalPathProvisioner
local_path_provisioner = LocalPathProvisioner(
    resource_name="local-path-storage",
    kubernetes_provider=kubernetes_provider,
    opts=pulumi.ResourceOptions(depends_on=[cluster])
)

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
    system_layer_deps = [cluster, metallb, local_path_provisioner]
else:
    system_layer_deps = [cluster, local_path_provisioner]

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

# 1.4 NVIDIA GPU Operator
# First we deploy the DCGM Monitor (ConfigMaps) so we can inject them into the Operator
dcgm_monitor = DCGMMonitor(
    resource_name="dcgm-monitor",
    kubernetes_provider=kubernetes_provider,
    namespace="gpu-operator", # ConfigMap must be in same NS as Exporter
    monitoring_namespace="monitoring",
    opts=pulumi.ResourceOptions(depends_on=[cluster])
)

gpu_operator = GpuOperator(
    resource_name="nvidia-gpu-operator",
    kubernetes_provider=kubernetes_provider,
    values={
        "dcgmExporter": {
            "config": {
                "name": dcgm_monitor.config_map_name
            }
        }
    },
    opts=pulumi.ResourceOptions(depends_on=[cluster, dcgm_monitor])
)

# 1.5 StackGres Operator
stackgres_domain = f"stackgres.{server_ip}.nip.io"
# Default password as requested by user
stackgres_password = config.get_secret("stackgres_admin_password")
if not stackgres_password:
    stackgres_password = pulumi.Output.secret("6ce6-f365-438d-9c8")

stackgres_operator = StackGresOperator(
    resource_name="stackgres-operator",
    kubernetes_provider=kubernetes_provider,
    namespace=stackgres_namespace,
    admin_ingress_domain=stackgres_domain,
    admin_user="admin",
    admin_password=stackgres_password,
    opts=pulumi.ResourceOptions(depends_on=[cluster])
)

system_ready = [traefik, cert_manager, stackgres_operator]


# --- LEVEL 2: Observability (Monitoring & Logging) ---
# Monitoring comes before Data Layer because databases often need ServiceMonitors/PodMonitors (CRDs)

tempo = TempoService(
    resource_name="tempo",
    kubernetes_provider=kubernetes_provider,
    namespace="monitoring",
    opts=pulumi.ResourceOptions(depends_on=system_ready)
)

otel_collector = OtelCollectorService(
    resource_name="otel-collector",
    kubernetes_provider=kubernetes_provider,
    tempo_endpoint="tempo:4317",
    namespace="monitoring",
    opts=pulumi.ResourceOptions(depends_on=[tempo])
)

loki = LokiService(
    resource_name="loki",
    kubernetes_provider=kubernetes_provider,
    namespace="monitoring",
    opts=pulumi.ResourceOptions(depends_on=system_ready)
)

promtail = PromtailService(
    resource_name="promtail",
    kubernetes_provider=kubernetes_provider,
    loki_endpoint=loki.service_url,
    namespace="monitoring",
    opts=pulumi.ResourceOptions(depends_on=[loki])
)

pyroscope = PyroscopeService(
    resource_name="pyroscope",
    kubernetes_provider=kubernetes_provider,
    namespace="monitoring",
    opts=pulumi.ResourceOptions(depends_on=system_ready)
)

monitoring_domain = f"grafana.{server_ip}.nip.io"
monitoring = MonitoringService(
    resource_name="monitoring-stack",
    kubernetes_provider=kubernetes_provider,
    domain=monitoring_domain,
    issuer_name=cert_manager.active_issuer_name,
    tempo_url=tempo.service_url,
    loki_url=loki.service_url,
    pyroscope_url=pyroscope.service_url,
    custom_values={
        "grafana": {
            "ingress": {
                "ingressClassName": "traefik-ingress-release"
            }
        }
    },
    opts=pulumi.ResourceOptions(depends_on=[tempo, otel_collector, loki, promtail, pyroscope])
)

# 2.2 GPU Starvation Observability (Dashboards & Alerts)
# Must wait for Monitoring (Prometheus/Grafana) to be ready
gpu_dashboard = GPUStarvationDashboard(
    resource_name="gpu-starvation-dashboard",
    kubernetes_provider=kubernetes_provider,
    namespace="monitoring",
    opts=pulumi.ResourceOptions(depends_on=[monitoring])
)

gpu_alerts = GPUStarvationAlerts(
    resource_name="gpu-starvation-alerts",
    kubernetes_provider=kubernetes_provider,
    namespace="monitoring",
    opts=pulumi.ResourceOptions(depends_on=[monitoring])
)

observability_ready = [monitoring]


# --- LEVEL 3: Data Layer (Databases & Queues) ---

# 3.1 Redis Operator & Instance
redis_operator = RedisOperator(
    resource_name="redis-operator",
    kubernetes_provider=kubernetes_provider,
    opts=pulumi.ResourceOptions(depends_on=system_ready)
)

redis_domain = f"redis.{server_ip}.nip.io"
redis = RedisInstance(
    resource_name="redis-instance",
    kubernetes_provider=kubernetes_provider,
    namespace="redis",
    instance_name="redis-standalone",
    external_ip=server_ip,
    redisinsight_domain=redis_domain,
    opts=pulumi.ResourceOptions(depends_on=[redis_operator] + observability_ready)
)

# 3.2 RabbitMQ Operator & Cluster
rabbitmq_operator = RabbitMQOperator(
    resource_name="rabbitmq-operator",
    kubernetes_provider=kubernetes_provider,
    opts=pulumi.ResourceOptions(depends_on=system_ready)
)

rabbitmq_domain = f"rabbitmq.{server_ip}.nip.io"
rabbitmq = RabbitMQCluster(
    resource_name="rabbitmq-cluster",
    kubernetes_provider=kubernetes_provider,
    namespace="rabbitmq",
    domain=rabbitmq_domain,
    issuer_name=cert_manager.active_issuer_name,
    opts=pulumi.ResourceOptions(depends_on=[rabbitmq_operator] + observability_ready)
)

# 3.3 StackGres Cluster (Postgres)
# Create Namespace for the database cluster
from pulumi_kubernetes.core.v1 import Namespace, Secret

pg_namespace_resource = Namespace(
    "pg-namespace",
    metadata={"name": pg_cluster_namespace},
    opts=pulumi.ResourceOptions(provider=kubernetes_provider)
)

# 3.4 MinIO (Moved up for Backup dependency)
# MinIO creates PrometheusRules, so it MUST wait for Monitoring stack (which installs Prometheus Operator CRDs)
minio_namespace = "storage"
minio_namespace_resource = Namespace(
    "minio-namespace",
    metadata={"name": minio_namespace},
    opts=pulumi.ResourceOptions(provider=kubernetes_provider)
)

minio_api_domain = f"minio.{server_ip}.nip.io"
minio_console_domain = f"minio-console.{server_ip}.nip.io"
minio = MinioService(
    resource_name="minio-backup",
    kubernetes_provider=kubernetes_provider,
    namespace=minio_namespace,
    secret_name="minio-creds", 
    api_domain=minio_api_domain,
    console_domain=minio_console_domain,
    opts=pulumi.ResourceOptions(depends_on=[monitoring, minio_namespace_resource]) 
)

stackgres_cluster = StackGresCluster(
    resource_name="pg-cluster",
    kubernetes_provider=kubernetes_provider,
    namespace=pg_cluster_namespace,
    postgres_version=pg_version,
    instances=pg_instances,
    storage_class=pg_storage_class,
    storage_size=pg_volume_size,
    # Backup Configuration
    backups_enabled=True,
    # minio_endpoint="http://minio.storage.svc.cluster.local:9000",
    # minio_access_key=minio.access_key,
    # minio_secret_key=minio.secret_key,
    opts=pulumi.ResourceOptions(
        depends_on=[stackgres_operator.release, pg_namespace_resource, minio]
    )
)



data_layer_ready = [redis, rabbitmq, stackgres_cluster]


# --- LEVEL 4: Application Layer (ArgoCD) ---

# 3.1 ArgoCD
gitops_repo_token = config.get_secret("gitops_repo_token")
gitops_repo_url = "https://github.com/ShopGuard-AI/gitops"

argocd_repositories = []
if gitops_repo_token:
    argocd_repositories.append({
        "url": gitops_repo_url,
        "username": "Rasantis",
        "password": gitops_repo_token
    })

argocd_applications = []
if gitops_repo_token:
    argocd_applications.append({
        "name": "shopguard-app",
        "repoURL": gitops_repo_url,
        "path": ".", # Assuming root of the repo
        "destination": {
            "server": "https://kubernetes.default.svc",
            "namespace": "shopguard"
        },
        "syncPolicy": {
            "automated": {
                "prune": True,
                "selfHeal": True
            },
            "syncOptions": [
                "CreateNamespace=true"
            ]
        },
        "ignoreDifferences": [
            {
                "group": "argoproj.io",
                "kind": "ApplicationSet",
                "name": "shopguard-appset",
                "jsonPointers": ["/spec/template/spec/ignoreDifferences"]
            }
        ]
    })

argocd_domain = f"argocd.{server_ip}.nip.io"
argocd = ArgoCDService(
    resource_name="argocd-gitops",
    kubernetes_provider=kubernetes_provider,
    network_mode=network_mode,
    domain=argocd_domain,
    issuer_name=cert_manager.active_issuer_name,
    repositories=argocd_repositories,
    applications=argocd_applications,
    custom_values={
        "server": {
            "ingress": {
                "ingressClassName": "traefik-ingress-release"
            }
        }
    },
    opts=pulumi.ResourceOptions(depends_on=system_ready)
)


# --- Shared Secrets for ShopGuard Applications ---
# These namespaces are used by the applications deployed via ArgoCD.
# We pre-create them to inject the image pull secret.

shopguard_app_namespaces = [
    "shopguard",
    "service-manager",
    "stream-event-handler",
    "streaming-server",
    "triton",
    "default"
]



if gitops_repo_token:
    # Create the docker-registry secret data
    def get_docker_config(token):
        if not token:
            return ""
        auth = base64.b64encode(f"Rasantis:{token}".encode()).decode()
        return json.dumps({
            "auths": {
                "ghcr.io": {
                    "auth": auth
                }
            }
        })

    docker_config_json = gitops_repo_token.apply(get_docker_config)
    
    for ns in shopguard_app_namespaces:
        secret_opts = pulumi.ResourceOptions(provider=kubernetes_provider)
        
        if ns != "default":
            # Create Namespace
            ns_resource = Namespace(
                f"ns-{ns}",
                metadata={"name": ns},
                opts=pulumi.ResourceOptions(provider=kubernetes_provider)
            )
            secret_opts = pulumi.ResourceOptions(provider=kubernetes_provider, depends_on=[ns_resource])

        # Create Secret
        Secret(
            f"ghcr-secret-{ns}",
            metadata={
                "name": "ghcr-secret",
                "namespace": ns
            },
            type="kubernetes.io/dockerconfigjson",
            string_data={
                ".dockerconfigjson": docker_config_json
            },
            opts=secret_opts
        )

# --- EXPORTS ---

# Infrastructure
export_cluster_info(cluster.kubeconfig, server_ip, network_mode, letsencrypt_env)
export_cert_manager_info(cert_manager.active_issuer_name, cert_manager.production_issuer_name, cert_manager.staging_issuer_name)
export_traefik_info(server_ip)

# GitOps
export_argocd_info(argocd_domain, argocd.release.namespace)

# Database
export_redis_info(redis.insight_url, server_ip)
export_minio_info(minio.api_url, minio.console_url)
export_postgres_cluster_info(stackgres_cluster.namespace, stackgres_cluster.cluster_name, "superuser-password", stackgres_operator.admin_url)

# Monitoring
export_monitoring_info(monitoring.url)
export_otel_info(server_ip, "monitoring")
export_pyroscope_info(pyroscope.service_url)

# Messaging
export_rabbitmq_info(rabbitmq.url, server_ip)
