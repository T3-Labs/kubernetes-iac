import pulumi
from pulumi_command import remote
from typing import Optional


class Rke2Cluster(pulumi.ComponentResource):
    """
    Component Resource for provisioning an RKE2 Kubernetes cluster on a remote server.
    
    This component connects to a remote server via SSH and installs RKE2 (Rancher Kubernetes Engine 2),
    which is a fully conformant, CNCF-certified Kubernetes distribution.
    """

    def __init__(
        self, 
        resource_name: str, 
        server_ip: str, 
        ssh_user: str, 
        ssh_private_key: str, 
        opts: Optional[pulumi.ResourceOptions] = None
    ) -> None:
        """
        Initializes the RKE2 cluster installation.

        Args:
            resource_name: The unique name for this resource.
            server_ip: The IP address of the target server.
            ssh_user: The SSH user for authentication.
            ssh_private_key: The private SSH key content or path.
            opts: Additional Pulumi resource options.
        """
        super().__init__('custom:infrastructure:Rke2Cluster', resource_name, None, opts)

        connection_args = remote.ConnectionArgs(
            host=server_ip,
            user=ssh_user,
            private_key=ssh_private_key,
        )

        self._create_rke2_config(resource_name, connection_args, server_ip, ssh_user)
        self._install_rke2(resource_name, connection_args)
        self._start_rke2_service(resource_name, connection_args)
        self._wait_for_kubeconfig(resource_name, connection_args)
        self._retrieve_kubeconfig(resource_name, connection_args, server_ip, ssh_user)

        self.register_outputs({'kubeconfig': self.kubeconfig})

    def _create_rke2_config(
        self, 
        resource_name: str, 
        connection_args: remote.ConnectionArgs, 
        server_ip: str,
        ssh_user: str
    ) -> None:
        """
        Creates the RKE2 configuration file with TLS SAN for remote access.
        """
        config_yaml_content = f"tls-san:\\n  - \\\"{server_ip}\\\""
        sudo_prefix = "sudo " if ssh_user != "root" else ""
        
        self.config_command = remote.Command(
            f"{resource_name}-config",
            connection=connection_args,
            create=f"{sudo_prefix}mkdir -p /etc/rancher/rke2/ && {sudo_prefix}bash -c 'echo \"{config_yaml_content}\" > /etc/rancher/rke2/config.yaml'",
            opts=pulumi.ResourceOptions(parent=self)
        )

    def _install_rke2(
        self, 
        resource_name: str, 
        connection_args: remote.ConnectionArgs
    ) -> None:
        """
        Installs RKE2 using the official installation script.
        """
        self.install_command = remote.Command(
            f"{resource_name}-install",
            connection=connection_args,
            create="curl -sfL https://get.rke2.io | sudo sh -",
            opts=pulumi.ResourceOptions(parent=self, depends_on=[self.config_command])
        )

    def _start_rke2_service(
        self, 
        resource_name: str, 
        connection_args: remote.ConnectionArgs
    ) -> None:
        """
        Enables and starts the RKE2 server service.
        """
        self.start_command = remote.Command(
            f"{resource_name}-start",
            connection=connection_args,
            create="sudo systemctl enable --now rke2-server.service",
            opts=pulumi.ResourceOptions(parent=self, depends_on=[self.install_command])
        )

    def _wait_for_kubeconfig(
        self, 
        resource_name: str, 
        connection_args: remote.ConnectionArgs
    ) -> None:
        """
        Waits for the RKE2 kubeconfig file to be generated.
        """
        self.wait_command = remote.Command(
            f"{resource_name}-wait-kubeconfig",
            connection=connection_args,
            create="timeout 180s bash -c 'until sudo test -f /etc/rancher/rke2/rke2.yaml; do sleep 5; done'",
            opts=pulumi.ResourceOptions(parent=self, depends_on=[self.start_command])
        )

    def _retrieve_kubeconfig(
        self, 
        resource_name: str, 
        connection_args: remote.ConnectionArgs, 
        server_ip: str, 
        ssh_user: str
    ) -> None:
        """
        Retrieves the kubeconfig file and replaces localhost with the server IP.
        """
        kubeconfig_raw = remote.Command(
            f"{resource_name}-kubeconfig-read",
            connection=connection_args,
            create="sudo cat /etc/rancher/rke2/rke2.yaml",
            opts=pulumi.ResourceOptions(parent=self, depends_on=[self.wait_command])
        ).stdout

        def replace_server_address(config_content: str) -> str:
            if not config_content:
                return ""
            return config_content.replace("127.0.0.1", server_ip)

        self.kubeconfig = kubeconfig_raw.apply(replace_server_address)
