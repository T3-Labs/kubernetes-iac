import pulumi

def export_rabbitmq_info(rabbitmq_url, server_ip):
    pulumi.export("rabbitmq_management_url", rabbitmq_url)
    pulumi.export("rabbitmq_amqp_string", pulumi.Output.from_input(server_ip).apply(lambda ip: f"amqp://user:password@{ip}:30672"))
