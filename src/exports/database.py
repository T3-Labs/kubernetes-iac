import pulumi

def export_redis_info(redis_url, server_ip):
    pulumi.export("redis_insight_url", redis_url)
    pulumi.export("redis_password", "redispassword")
    pulumi.export("redis_local_access", pulumi.Output.from_input(server_ip).apply(lambda ip: f"{ip}:30379"))

def export_minio_info(api_url, console_url):
    pulumi.export("minio_api_url", api_url)
    pulumi.export("minio_console_url", console_url)

def export_postgres_cluster_info(namespace, cluster_name, superuser_password_secret_name, admin_url=None):
    # StackGres Services
    # RW: <cluster_name>
    # RO: <cluster_name>-replicas
    
    # We use Output.all because we are composing strings from potential Outputs
    
    # The default StackGres secret key for superuser password is 'superuser-password'
    # The secret name is usually <cluster-name>

    rw_service = pulumi.Output.all(namespace, cluster_name).apply(lambda args: f"{args[1]}.{args[0]}.svc.cluster.local")
    ro_service = pulumi.Output.all(namespace, cluster_name).apply(lambda args: f"{args[1]}-replicas.{args[0]}.svc.cluster.local")

    pulumi.export("postgres_rw_service", rw_service)
    pulumi.export("postgres_ro_service", ro_service)

    # Simplified Connection String for 'postgres' user
    pulumi.export(
        "postgres_rw_connection_string", 
        pulumi.Output.all(rw_service, cluster_name).apply(
            lambda args: f"postgresql://postgres:<retrive_from_secret_{args[1]}>@{args[0]}:5432/postgres"
        )
    )
    
    # Note: Retrieving the actual password content from a Secret in Pulumi export is possible 
    # but often masked. We export the Secret Name so the user can find it.
    pulumi.export("postgres_superuser_secret", cluster_name)
    pulumi.export("postgres_username", "postgres")

    # StackGres Admin UI
    if admin_url:
        pulumi.export("stackgres_admin_ui_url", admin_url)

    # If using kubectl port-forward (Corrected mapping local 9443 to remote 443):
    pulumi.export("stackgres_admin_ui_cmd", "kubectl port-forward -n stackgres svc/stackgres-restapi 9443:443")

