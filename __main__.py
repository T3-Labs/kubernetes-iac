import pulumi
from pulumi_kubernetes import Provider
import pulumi_command as command

from src.config import ProjectConfig
from src.infrastructure.cluster import Rke2Cluster
from src.services import (
    # System
    TraefikIngress,
    MetalLBService,
    CertManagerService,
    CnpgOperator,
    NetworkPolicies,
    PodDisruptionBudgets,
    GpuOperator,
    # Data
    RedisService,
    RabbitMQService,
    CnpgCluster,
    CnpgPgbouncer,
    CnpgPgbouncerHpa,
    MinioService,
    # Observability
    MonitoringService,
    CnpgMonitoring,
    LokiService,
    PromtailService,
    TempoService,
    OtelCollectorService,
    PlatformAlerts,
    DCGMMonitor,
    GPUStarvationAlerts,
    GPUStarvationDashboard,
    # Apps
    ArgoCDService,
    RancherDashboard,
)

cfg = ProjectConfig()
creds = cfg.credentials
cnpg = cfg.cnpg
net = cfg.network

# ─── LEVEL 0: Infrastructure ───────────────────────────────────────

cluster = Rke2Cluster(
    resource_name="onprem-cluster",
    server_ip=cfg.server_ip,
    ssh_user=cfg.ssh_user,
    ssh_private_key=cfg.ssh_private_key,
    install_mode=cfg.install_mode,
    rke2_version=cfg.rke2_version,
)

kubernetes_provider = Provider("k8s-provider", kubeconfig=cluster.kubeconfig)

# ─── LEVEL 1: System Layer ─────────────────────────────────────────

if net.mode == "metallb":
    if not net.metallb_ip_range_list:
        raise Exception("network_mode='metallb' requires 'metallb_ip_range' config.")
    metallb = MetalLBService(
        resource_name="metallb",
        kubernetes_provider=kubernetes_provider,
        ip_range=net.metallb_ip_range_list,
        namespace="metallb-system",
        opts=pulumi.ResourceOptions(depends_on=[cluster]),
    )
    system_layer_deps = [cluster, metallb]
else:
    system_layer_deps = [cluster]

traefik = TraefikIngress(
    resource_name="traefik-ingress",
    kubernetes_provider=kubernetes_provider,
    network_mode=net.mode,
    opts=pulumi.ResourceOptions(depends_on=system_layer_deps),
)

cert_manager = CertManagerService(
    resource_name="cert-manager",
    kubernetes_provider=kubernetes_provider,
    email=net.letsencrypt_email or "admin@example.com",
    environment=net.letsencrypt_env,
    enable_staging=True,
    opts=pulumi.ResourceOptions(depends_on=[traefik]),
)

cnpg_operator = CnpgOperator(
    resource_name="cnpg-operator",
    kubernetes_provider=kubernetes_provider,
    version=cnpg.operator_version,
    opts=pulumi.ResourceOptions(depends_on=[cluster]),
)

system_ready = [traefik, cert_manager, cnpg_operator]

# ─── LEVEL 2: Data & Observability ─────────────────────────────────

# Network policies (applied after namespace exists)
network_policies = NetworkPolicies(
    resource_name="network-policies",
    kubernetes_provider=kubernetes_provider,
    cnpg_namespace=cnpg.namespace,
    opts=pulumi.ResourceOptions(depends_on=system_ready),
)

# Data services
redis = RedisService(
    resource_name="redis-service",
    kubernetes_provider=kubernetes_provider,
    domain=cfg.domain("redis"),
    issuer_name=cert_manager.active_issuer_name,
    redis_password=creds.redis_password,
    opts=pulumi.ResourceOptions(depends_on=system_ready),
)

rabbitmq = RabbitMQService(
    resource_name="rabbitmq-service",
    kubernetes_provider=kubernetes_provider,
    domain=cfg.domain("rabbitmq"),
    issuer_name=cert_manager.active_issuer_name,
    rabbitmq_user=creds.rabbitmq_user,
    rabbitmq_password=creds.rabbitmq_password,
    rabbitmq_erlang_cookie=creds.rabbitmq_erlang_cookie,
    opts=pulumi.ResourceOptions(depends_on=system_ready),
)

# CNPG readiness gate
cnpg_dependency = [cnpg_operator.manifest]
if cfg.install_mode == "ssh":
    cnpg_ready_check = command.remote.Command(
        "cnpg-ready-check",
        connection=command.remote.ConnectionArgs(
            host=cfg.server_ip,
            user=cfg.ssh_user,
            private_key=cfg.ssh_private_key,
        ),
        create=(
            "sudo /bin/bash -c '"
            "KUBECONFIG=/etc/rancher/rke2/rke2.yaml; "
            "KUBECTL=/var/lib/rancher/rke2/bin/kubectl; "
            "until $KUBECTL get ns cnpg-system --kubeconfig $KUBECONFIG 2>/dev/null; "
            'do echo "Waiting for cnpg-system namespace..."; sleep 5; done; '
            "until $KUBECTL get deployment -n cnpg-system cnpg-controller-manager "
            "--kubeconfig $KUBECONFIG 2>/dev/null; "
            'do echo "Waiting for cnpg-controller-manager deployment..."; sleep 5; done; '
            "$KUBECTL rollout status deployment -n cnpg-system cnpg-controller-manager "
            "--timeout=300s --kubeconfig $KUBECONFIG && sleep 10'"
        ),
        opts=pulumi.ResourceOptions(depends_on=[cnpg_operator.manifest], parent=cnpg_operator),
    )
    cnpg_dependency = [cnpg_ready_check]

cnpg_monitoring = CnpgMonitoring(
    resource_name="cnpg-monitoring",
    kubernetes_provider=kubernetes_provider,
    namespace=cnpg.namespace,
    opts=pulumi.ResourceOptions(depends_on=[cnpg_operator]),
)

cnpg_cluster = CnpgCluster(
    resource_name="cnpg-cluster",
    kubernetes_provider=kubernetes_provider,
    namespace=cnpg.namespace,
    storage_class=cnpg.storage_class,
    volume_size=cnpg.volume_size,
    instances=cnpg.instances,
    postgres_version=cnpg.pg_version,
    database_name=cnpg.db_name,
    app_username=cnpg.app_user,
    app_password=cnpg.app_password,
    superuser_password=cnpg.superuser_password,
    minio_access_key=creds.minio_access_key,
    minio_secret_key=creds.minio_secret_key,
    opts=pulumi.ResourceOptions(depends_on=cnpg_dependency),
)

minio = MinioService(
    resource_name="minio-backup",
    kubernetes_provider=kubernetes_provider,
    namespace=cnpg.namespace,
    secret_name="backup-secret",
    api_domain=cfg.domain("minio"),
    console_domain=cfg.domain("minio-console"),
    opts=pulumi.ResourceOptions(depends_on=[cnpg_cluster]),
)

# Observability stack
tempo = TempoService(
    resource_name="tempo",
    kubernetes_provider=kubernetes_provider,
    namespace=cnpg.namespace,
    opts=pulumi.ResourceOptions(depends_on=system_ready),
)

otel_collector = OtelCollectorService(
    resource_name="otel-collector",
    kubernetes_provider=kubernetes_provider,
    tempo_endpoint="tempo:4317",
    namespace=cnpg.namespace,
    opts=pulumi.ResourceOptions(depends_on=[tempo]),
)

loki = LokiService(
    resource_name="loki",
    kubernetes_provider=kubernetes_provider,
    namespace=cnpg.namespace,
    opts=pulumi.ResourceOptions(depends_on=system_ready),
)

promtail = PromtailService(
    resource_name="promtail",
    kubernetes_provider=kubernetes_provider,
    loki_endpoint=loki.service_url,
    namespace=cnpg.namespace,
    opts=pulumi.ResourceOptions(depends_on=[loki]),
)

monitoring = MonitoringService(
    resource_name="monitoring-stack",
    kubernetes_provider=kubernetes_provider,
    domain=cfg.domain("grafana"),
    issuer_name=cert_manager.active_issuer_name,
    grafana_admin_password=creds.grafana_admin_password,
    tempo_url=tempo.service_url,
    loki_url=loki.service_url,
    opts=pulumi.ResourceOptions(depends_on=[tempo, otel_collector, loki, promtail]),
)

# Platform-wide alerts (cert expiry, node pressure, backup failures, etc.)
platform_alerts = PlatformAlerts(
    resource_name="platform-alerts",
    kubernetes_provider=kubernetes_provider,
    namespace="monitoring",
    opts=pulumi.ResourceOptions(depends_on=[monitoring]),
)

# ─── LEVEL 3: Application Layer ────────────────────────────────────

pgbouncer = CnpgPgbouncer(
    resource_name="cnpg-pgbouncer",
    kubernetes_provider=kubernetes_provider,
    cluster_namespace=cnpg.namespace,
    cluster_name=cnpg_cluster.cluster_name,
    app_secret_name=cnpg_cluster.app_secret_name,
    database_name=cnpg.db_name,
    replicas=cnpg.pooler_replicas,
    max_client_conn=cnpg.pooler_max_conn,
    default_pool_size=cnpg.pooler_default_size,
    rw_node_port=30442,
    ro_node_port=30443,
    opts=pulumi.ResourceOptions(depends_on=[cnpg_cluster]),
)

pgbouncer_hpa = CnpgPgbouncerHpa(
    resource_name="cnpg-pgbouncer",
    kubernetes_provider=kubernetes_provider,
    namespace=cnpg.namespace,
    rw_deployment=pgbouncer.rw_name,
    ro_deployment=pgbouncer.ro_name,
    min_replicas=cnpg.hpa_min_replicas,
    max_replicas=cnpg.hpa_max_replicas,
    target_active_connections=cnpg.hpa_target_conns,
    opts=pulumi.ResourceOptions(depends_on=[pgbouncer]),
)

# PDBs for PgBouncer
pdbs = PodDisruptionBudgets(
    resource_name="pdbs",
    kubernetes_provider=kubernetes_provider,
    cnpg_namespace=cnpg.namespace,
    opts=pulumi.ResourceOptions(depends_on=[pgbouncer]),
)

argocd = ArgoCDService(
    resource_name="argocd-gitops",
    kubernetes_provider=kubernetes_provider,
    network_mode=net.mode,
    domain=cfg.domain("argocd"),
    issuer_name=cert_manager.active_issuer_name,
    opts=pulumi.ResourceOptions(depends_on=system_ready),
)

rancher = RancherDashboard(
    resource_name="rancher-dashboard",
    kubernetes_provider=kubernetes_provider,
    hostname=cfg.domain("rancher"),
    bootstrap_password=creds.rancher_bootstrap_password,
    opts=pulumi.ResourceOptions(depends_on=[cert_manager, traefik]),
)

# ─── GPU Stack (conditional — only if gpu_enabled=true) ─────────────

if cfg.gpu_enabled:
    gpu_operator = GpuOperator(
        resource_name="gpu-operator",
        kubernetes_provider=kubernetes_provider,
        opts=pulumi.ResourceOptions(depends_on=[cluster]),
    )

    dcgm_monitor = DCGMMonitor(
        resource_name="dcgm-monitor",
        kubernetes_provider=kubernetes_provider,
        opts=pulumi.ResourceOptions(depends_on=[gpu_operator, monitoring]),
    )

    gpu_alerts = GPUStarvationAlerts(
        resource_name="gpu-alerts",
        kubernetes_provider=kubernetes_provider,
        opts=pulumi.ResourceOptions(depends_on=[monitoring]),
    )

    gpu_dashboard = GPUStarvationDashboard(
        resource_name="gpu-dashboard",
        kubernetes_provider=kubernetes_provider,
        opts=pulumi.ResourceOptions(depends_on=[monitoring]),
    )

    pulumi.export("gpu_enabled", True)
    pulumi.export("gpu_operator_namespace", "gpu-operator")
else:
    pulumi.log.info("GPU support disabled. Set 'gpu_enabled=true' to enable NVIDIA GPU Operator.")
    pulumi.export("gpu_enabled", False)

# ─── EXPORTS ────────────────────────────────────────────────────────

# Infrastructure
pulumi.export("kubeconfig", cluster.kubeconfig)
pulumi.export("server_ip", cfg.server_ip)
pulumi.export("network_mode", net.mode)
pulumi.export("letsencrypt_env", net.letsencrypt_env)
pulumi.export("issuer_active", cert_manager.active_issuer_name)

# URLs
pulumi.export("traefik_dashboard_url", f"http://{cfg.domain('traefik')}/dashboard/")
pulumi.export("argocd_url", f"http://{cfg.domain('argocd')}")
pulumi.export("rancher_url", rancher.url)
pulumi.export("redis_insight_url", redis.url)
pulumi.export("rabbitmq_management_url", rabbitmq.url)
pulumi.export("grafana_url", monitoring.url)
pulumi.export("minio_api_url", minio.api_url)
pulumi.export("minio_console_url", minio.console_url)

# ArgoCD password retrieval command (no secrets in exports)
pulumi.export(
    "argocd_admin_password_command",
    pulumi.Output.concat(
        "kubectl -n ", argocd.release.namespace,
        " get secret argocd-initial-admin-secret -o jsonpath={.data.password} | base64 -d",
    ),
)

# OTel
pulumi.export("otel_receiver_grpc", f"otel-collector.{cnpg.namespace}.svc:4317")

# PostgreSQL — service names only, no passwords in exports
rw_svc = f"pg-cluster-rw.{cnpg.namespace}.svc.cluster.local"
ro_svc = f"pg-cluster-ro.{cnpg.namespace}.svc.cluster.local"
pulumi.export("cnpg_rw_service", rw_svc)
pulumi.export("cnpg_ro_service", ro_svc)
pulumi.export("cnpg_database", cnpg.db_name)
pulumi.export("cnpg_user", cnpg.app_user)

# PgBouncer endpoints (no passwords)
pulumi.export("pgbouncer_rw_endpoint", f"{cfg.server_ip}:30442")
pulumi.export("pgbouncer_ro_endpoint", f"{cfg.server_ip}:30443")

# RabbitMQ endpoint (no passwords)
pulumi.export("rabbitmq_amqp_endpoint", f"{cfg.server_ip}:30672")
pulumi.export("rabbitmq_user", creds.rabbitmq_user)

# Redis endpoint (no passwords)
pulumi.export("redis_endpoint", f"{cfg.server_ip}:30379")
