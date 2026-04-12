import pulumi

def export_cluster_info(kubeconfig, server_ip, network_mode, letsencrypt_env):
    pulumi.export("kubeconfig", kubeconfig)
    pulumi.export("server_ip", server_ip)
    pulumi.export("network_mode", network_mode)
    pulumi.export("letsencrypt_env", letsencrypt_env)

def export_cert_manager_info(active_issuer, production_issuer, staging_issuer):
    pulumi.export("issuer_active", active_issuer)
    pulumi.export("issuer_production", production_issuer)
    pulumi.export("issuer_staging", staging_issuer)

def export_traefik_info(server_ip):
    pulumi.export(
        "traefik_dashboard_url", 
        pulumi.Output.from_input(server_ip).apply(lambda ip: f"http://traefik.{ip}.nip.io/dashboard/")
    )
