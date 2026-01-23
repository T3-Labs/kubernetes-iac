import pulumi

def export_redis_info(redis_url, server_ip):
    pulumi.export("redis_insight_url", redis_url)
    pulumi.export("redis_password", "redispassword")
    pulumi.export("redis_local_access", pulumi.Output.from_input(server_ip).apply(lambda ip: f"{ip}:30379"))

def export_minio_info(api_url, console_url):
    pulumi.export("minio_api_url", api_url)
    pulumi.export("minio_console_url", console_url)

def export_postgres_cluster_info(cnpg_namespace, cnpg_app_user, cnpg_app_password, cnpg_db_name):
    # These are strings usually, but wrapping in Output handles both
    ns_out = pulumi.Output.from_input(cnpg_namespace)
    
    cnpg_rw_svc = ns_out.apply(lambda ns: f"pg-cluster-rw.{ns}.svc.cluster.local")
    cnpg_ro_svc = ns_out.apply(lambda ns: f"pg-cluster-ro.{ns}.svc.cluster.local")

    pulumi.export("cnpg_rw_service", cnpg_rw_svc)
    pulumi.export("cnpg_ro_service", cnpg_ro_svc)
    
    pulumi.export(
        "cnpg_rw_connection_string", 
        pulumi.Output.all(cnpg_app_user, cnpg_app_password, cnpg_rw_svc, cnpg_db_name).apply(
            lambda args: f"postgresql://{args[0]}:{args[1]}@{args[2]}:5432/{args[3]}"
        )
    )
    pulumi.export(
        "cnpg_ro_connection_string", 
        pulumi.Output.all(cnpg_app_user, cnpg_app_password, cnpg_ro_svc, cnpg_db_name).apply(
            lambda args: f"postgresql://{args[0]}:{args[1]}@{args[2]}:5432/{args[3]}"
        )
    )


def export_pgbouncer_info(server_ip, cnpg_app_user, cnpg_app_password, cnpg_db_name):
    pulumi.export("pgbouncer_rw_nodeport", pulumi.Output.from_input(server_ip).apply(lambda ip: f"{ip}:30442"))
    pulumi.export("pgbouncer_ro_nodeport", pulumi.Output.from_input(server_ip).apply(lambda ip: f"{ip}:30443"))
    
    pulumi.export(
        "pgbouncer_rw_connection_string", 
        pulumi.Output.all(cnpg_app_user, cnpg_app_password, server_ip, cnpg_db_name).apply(
            lambda args: f"postgresql://{args[0]}:{args[1]}@{args[2]}:30442/{args[3]}"
        )
    )
    pulumi.export(
        "pgbouncer_ro_connection_string", 
        pulumi.Output.all(cnpg_app_user, cnpg_app_password, server_ip, cnpg_db_name).apply(
            lambda args: f"postgresql://{args[0]}:{args[1]}@{args[2]}:30443/{args[3]}"
        )
    )
