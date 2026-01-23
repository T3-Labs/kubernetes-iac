import pulumi

def export_redis_info(redis_url, server_ip):
    pulumi.export("redis_insight_url", redis_url)
    pulumi.export("redis_password", "redispassword")
    pulumi.export("redis_local_access", f"{server_ip}:30379")

def export_minio_info(api_url, console_url):
    pulumi.export("minio_api_url", api_url)
    pulumi.export("minio_console_url", console_url)

def export_postgres_cluster_info(cnpg_namespace, cnpg_app_user, cnpg_app_password, cnpg_db_name):
    cnpg_rw_svc = f"pg-cluster-rw.{cnpg_namespace}.svc.cluster.local"
    cnpg_ro_svc = f"pg-cluster-ro.{cnpg_namespace}.svc.cluster.local"

    pulumi.export("cnpg_rw_service", cnpg_rw_svc)
    pulumi.export("cnpg_ro_service", cnpg_ro_svc)
    pulumi.export("cnpg_rw_connection_string", f"postgresql://{cnpg_app_user}:{cnpg_app_password}@{cnpg_rw_svc}:5432/{cnpg_db_name}")
    pulumi.export("cnpg_ro_connection_string", f"postgresql://{cnpg_app_user}:{cnpg_app_password}@{cnpg_ro_svc}:5432/{cnpg_db_name}")


def export_pgbouncer_info(server_ip, cnpg_app_user, cnpg_app_password, cnpg_db_name):
    pulumi.export("pgbouncer_rw_nodeport", f"{server_ip}:30442")
    pulumi.export("pgbouncer_ro_nodeport", f"{server_ip}:30443")
    pulumi.export("pgbouncer_rw_connection_string", f"postgresql://{cnpg_app_user}:{cnpg_app_password}@{server_ip}:30442/{cnpg_db_name}")
    pulumi.export("pgbouncer_ro_connection_string", f"postgresql://{cnpg_app_user}:{cnpg_app_password}@{server_ip}:30443/{cnpg_db_name}")
