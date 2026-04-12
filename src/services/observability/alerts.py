from typing import Optional

import pulumi
import pulumi_kubernetes as k8s
from pulumi_kubernetes import Provider


class PlatformAlerts(pulumi.ComponentResource):
    """PrometheusRules for infrastructure-wide alerting."""

    def __init__(
        self,
        resource_name: str,
        kubernetes_provider: Provider,
        namespace: str = "monitoring",
        opts: Optional[pulumi.ResourceOptions] = None,
    ) -> None:
        super().__init__("custom:services:PlatformAlerts", resource_name, None, opts)

        k8s.apiextensions.CustomResource(
            f"{resource_name}-rules",
            api_version="monitoring.coreos.com/v1",
            kind="PrometheusRule",
            metadata={
                "name": "platform-alerts",
                "namespace": namespace,
                "labels": {"role": "alert-rules", "release": "kube-prometheus-stack"},
            },
            spec={
                "groups": [
                    {
                        "name": "cert-manager",
                        "rules": [
                            {
                                "alert": "CertificateExpiringSoon",
                                "expr": 'certmanager_certificate_expiration_timestamp_seconds - time() < 7 * 24 * 3600',
                                "for": "1h",
                                "labels": {"severity": "warning"},
                                "annotations": {
                                    "summary": "Certificate {{ $labels.name }} in {{ $labels.namespace }} expires in less than 7 days",
                                },
                            },
                        ],
                    },
                    {
                        "name": "node",
                        "rules": [
                            {
                                "alert": "NodeDiskPressure",
                                "expr": 'node_filesystem_avail_bytes{mountpoint="/"} / node_filesystem_size_bytes{mountpoint="/"} < 0.1',
                                "for": "5m",
                                "labels": {"severity": "critical"},
                                "annotations": {
                                    "summary": "Node {{ $labels.instance }} has less than 10% disk space",
                                },
                            },
                            {
                                "alert": "NodeMemoryPressure",
                                "expr": "(1 - node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes) > 0.9",
                                "for": "5m",
                                "labels": {"severity": "critical"},
                                "annotations": {
                                    "summary": "Node {{ $labels.instance }} memory usage above 90%",
                                },
                            },
                            {
                                "alert": "NodeCPUHigh",
                                "expr": '100 - (avg by(instance) (rate(node_cpu_seconds_total{mode="idle"}[5m])) * 100) > 90',
                                "for": "10m",
                                "labels": {"severity": "warning"},
                                "annotations": {
                                    "summary": "Node {{ $labels.instance }} CPU usage above 90%",
                                },
                            },
                        ],
                    },
                    {
                        "name": "pgbouncer",
                        "rules": [
                            {
                                "alert": "PgBouncerPoolExhaustion",
                                "expr": "pgbouncer_pools_server_active_connections / pgbouncer_pools_server_max_connections > 0.85",
                                "for": "5m",
                                "labels": {"severity": "warning"},
                                "annotations": {
                                    "summary": "PgBouncer pool {{ $labels.database }} is >85% used",
                                },
                            },
                        ],
                    },
                    {
                        "name": "loki",
                        "rules": [
                            {
                                "alert": "LokiStorageHigh",
                                "expr": 'kubelet_volume_stats_used_bytes{persistentvolumeclaim=~".*loki.*"} / kubelet_volume_stats_capacity_bytes{persistentvolumeclaim=~".*loki.*"} > 0.8',
                                "for": "10m",
                                "labels": {"severity": "warning"},
                                "annotations": {
                                    "summary": "Loki PVC usage above 80%",
                                },
                            },
                        ],
                    },
                    {
                        "name": "backup",
                        "rules": [
                            {
                                "alert": "CNPGBackupFailed",
                                "expr": "cnpg_collector_last_failed_backup_timestamp > cnpg_collector_last_available_backup_timestamp",
                                "for": "5m",
                                "labels": {"severity": "critical"},
                                "annotations": {
                                    "summary": "CNPG backup failed for cluster {{ $labels.cluster }}",
                                },
                            },
                            {
                                "alert": "CNPGNoRecentBackup",
                                "expr": "time() - cnpg_collector_last_available_backup_timestamp > 86400",
                                "for": "1h",
                                "labels": {"severity": "warning"},
                                "annotations": {
                                    "summary": "No backup in 24h for cluster {{ $labels.cluster }}",
                                },
                            },
                        ],
                    },
                    {
                        "name": "redis",
                        "rules": [
                            {
                                "alert": "RedisDown",
                                "expr": 'redis_up == 0',
                                "for": "1m",
                                "labels": {"severity": "critical"},
                                "annotations": {"summary": "Redis instance {{ $labels.instance }} is down"},
                            },
                            {
                                "alert": "RedisMemoryHigh",
                                "expr": "redis_memory_used_bytes / redis_memory_max_bytes > 0.85",
                                "for": "5m",
                                "labels": {"severity": "warning"},
                                "annotations": {"summary": "Redis memory usage above 85%"},
                            },
                        ],
                    },
                    {
                        "name": "rabbitmq",
                        "rules": [
                            {
                                "alert": "RabbitMQDown",
                                "expr": 'rabbitmq_up == 0',
                                "for": "1m",
                                "labels": {"severity": "critical"},
                                "annotations": {"summary": "RabbitMQ instance {{ $labels.instance }} is down"},
                            },
                            {
                                "alert": "RabbitMQQueueDepthHigh",
                                "expr": "rabbitmq_queue_messages_ready > 10000",
                                "for": "5m",
                                "labels": {"severity": "warning"},
                                "annotations": {"summary": "RabbitMQ queue {{ $labels.queue }} has >10k messages ready"},
                            },
                            {
                                "alert": "RabbitMQDiskAlarm",
                                "expr": "rabbitmq_alarms_free_disk_space_watermark > 0",
                                "for": "1m",
                                "labels": {"severity": "critical"},
                                "annotations": {"summary": "RabbitMQ disk alarm triggered"},
                            },
                        ],
                    },
                    {
                        "name": "traefik",
                        "rules": [
                            {
                                "alert": "TraefikHighErrorRate",
                                "expr": 'sum(rate(traefik_entrypoint_requests_total{code=~"5.."}[5m])) / sum(rate(traefik_entrypoint_requests_total[5m])) > 0.05',
                                "for": "5m",
                                "labels": {"severity": "warning"},
                                "annotations": {"summary": "Traefik error rate above 5%"},
                            },
                        ],
                    },
                    {
                        "name": "postgres-replication",
                        "rules": [
                            {
                                "alert": "PostgreSQLReplicationLag",
                                "expr": "cnpg_pg_replication_lag > 30",
                                "for": "5m",
                                "labels": {"severity": "warning"},
                                "annotations": {"summary": "PostgreSQL replication lag >30s on {{ $labels.pod }}"},
                            },
                            {
                                "alert": "PostgreSQLWALGrowth",
                                "expr": "cnpg_pg_wal_files_total > 100",
                                "for": "10m",
                                "labels": {"severity": "warning"},
                                "annotations": {"summary": "PostgreSQL WAL files >100 on {{ $labels.pod }}"},
                            },
                        ],
                    },
                ],
            },
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self),
        )

        self.register_outputs({})
