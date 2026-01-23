import pulumi

def export_monitoring_info(monitoring_url):
    pulumi.export("grafana_url", monitoring_url)
    pulumi.export("grafana_admin_password", "adminpassword")

def export_otel_info(server_ip, cnpg_namespace):
    pulumi.export(
        "otel_receiver_grpc", 
        f"http://{server_ip}:4317 (NodePort/LoadBalancer pending) or ClusterIP: otel-collector.{cnpg_namespace}.svc:4317"
    )
