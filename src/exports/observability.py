import pulumi

def export_monitoring_info(monitoring_url):
    pulumi.export("grafana_url", monitoring_url)
    pulumi.export("grafana_admin_password", "adminpassword")

def export_otel_info(server_ip, cnpg_namespace):
    pulumi.export(
        "otel_receiver_grpc", 
        pulumi.Output.all(server_ip, cnpg_namespace).apply(
            lambda args: f"http://{args[0]}:4317 (NodePort/LoadBalancer pending) or ClusterIP: otel-collector.{args[1]}.svc:4317"
        )
    )

def export_pyroscope_info(service_url):
    pulumi.export("pyroscope_service_url", service_url)
