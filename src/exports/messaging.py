import pulumi

def export_rabbitmq_info(rabbitmq_url, server_ip):
    pulumi.export("rabbitmq_management_url", rabbitmq_url)
    pulumi.export("rabbitmq_amqp_string", f"amqp://user:password@{server_ip}:30672")
