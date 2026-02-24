import pulumi
from pulumi_command import remote, local
from typing import Optional


class Rke2Cluster(pulumi.ComponentResource):
    """
    Component Resource for provisioning an RKE2 Kubernetes cluster either via SSH or locally.

    If install_mode is "ssh", commands run on the remote host using SSH. If "local", commands run
    on the current machine without SSH.
    """

    def __init__(
        self,
        resource_name: str,
        server_ip: str,
        ssh_user: Optional[str],
        ssh_private_key: Optional[str],
        ssh_passphrase: Optional[str] = None,
        install_mode: str = "ssh",
        opts: Optional[pulumi.ResourceOptions] = None
    ) -> None:
        """
        Initializes the RKE2 cluster installation.

        Args:
            resource_name: The unique name for this resource.
            server_ip: The IP address of the target server.
            ssh_user: The SSH user for authentication (ignored in local mode).
            ssh_private_key: The private SSH key content (ignored in local mode).
            ssh_passphrase: The passphrase for the private key (optional).
            install_mode: "ssh" to run commands remotely, "local" to run on the current machine.
            opts: Additional Pulumi resource options.
        """
        super().__init__('custom:infrastructure:Rke2Cluster', resource_name, None, opts)

        if install_mode not in {"ssh", "local"}:
            raise ValueError("install_mode must be either 'ssh' or 'local'")

        self.use_local = install_mode == "local"
        self.server_ip = server_ip
        self.ssh_user = ssh_user

        self.connection_args = None
        if not self.use_local:
            self.connection_args = remote.ConnectionArgs(
                host=server_ip,
                user=ssh_user,
                private_key=ssh_private_key,
                private_key_password=ssh_passphrase,
            )

        self._create_rke2_config(resource_name)
        self._install_rke2(resource_name)
        self._start_rke2_service(resource_name)
        self._wait_for_kubeconfig(resource_name)
        self._retrieve_kubeconfig(resource_name)

        self.register_outputs({'kubeconfig': self.kubeconfig})

    def _run_command(
        self,
        name: str,
        create: str,
        delete: Optional[str] = None,
        depends_on: Optional[list] = None
    ) -> pulumi.CustomResource:
        opts = pulumi.ResourceOptions(parent=self)
        if depends_on:
            opts = pulumi.ResourceOptions(parent=self, depends_on=depends_on)
        if self.use_local:
            return local.Command(name, create=create, delete=delete, opts=opts)
        return remote.Command(name, connection=self.connection_args, create=create, delete=delete, opts=opts)

    def _create_rke2_config(self, resource_name: str) -> None:
        needs_sudo = self.use_local or (self.ssh_user and self.ssh_user != "root")
        sudo_prefix = "sudo " if needs_sudo else ""
        config_content = (
            f"tls-san:\n"
            f"  - \"{self.server_ip}\"\n"
            f"disable:\n"
            f"  - rke2-ingress-nginx\n"
            f"kubelet-arg:\n"
            f"  - \"max-pods=300\"\n"
        )
        create_cmd = (
            f"{sudo_prefix}mkdir -p /etc/rancher/rke2/ && "
            f"{sudo_prefix}tee /etc/rancher/rke2/config.yaml >/dev/null <<'EOF'\n"
            f"{config_content}EOF"
        )
        self.config_command = self._run_command(f"{resource_name}-config", create_cmd)

    def _install_rke2(self, resource_name: str) -> None:
        create_cmd = "curl -sfL https://get.rke2.io | INSTALL_RKE2_VERSION=v1.31.4+rke2r1 sudo sh -"
        # Clean up RKE2 when destroying the stack
        delete_cmd = "sudo /usr/local/bin/rke2-uninstall.sh || true"
        
        self.install_command = self._run_command(
            f"{resource_name}-install",
            create=create_cmd,
            delete=delete_cmd,
            depends_on=[self.config_command]
        )

    def _start_rke2_service(self, resource_name: str) -> None:
        create_cmd = "sudo systemctl enable --now rke2-server.service"
        self.start_command = self._run_command(
            f"{resource_name}-start",
            create_cmd,
            depends_on=[self.install_command]
        )

    def _wait_for_kubeconfig(self, resource_name: str) -> None:
        create_cmd = "timeout 300s bash -c 'until sudo test -f /etc/rancher/rke2/rke2.yaml; do sleep 5; done'"
        self.wait_command = self._run_command(
            f"{resource_name}-wait-kubeconfig",
            create_cmd,
            depends_on=[self.start_command]
        )

    def _retrieve_kubeconfig(self, resource_name: str) -> None:
        needs_sudo = self.use_local or (self.ssh_user and self.ssh_user != "root")
        sudo_prefix = "sudo " if needs_sudo else ""
        create_cmd = f"{sudo_prefix}cat /etc/rancher/rke2/rke2.yaml"

        # Verify API is actually ready
        # This prevents "cluster unreachable" errors in downstream providers
        # We pass --kubeconfig explicitly because sudo might not preserve the KUBECONFIG env var
        api_check_cmd = (
            f"timeout 300s bash -c 'until {sudo_prefix}/var/lib/rancher/rke2/bin/kubectl --kubeconfig /etc/rancher/rke2/rke2.yaml get nodes; do sleep 5; done'"
        )
        
        self.api_ready = self._run_command(
            f"{resource_name}-api-ready",
            api_check_cmd,
            depends_on=[self.wait_command]
        )

        # Retrieve kubeconfig only after API is ready
        self.kubeconfig_raw = self._run_command(
            f"{resource_name}-kubeconfig-read",
            create_cmd,
            depends_on=[self.api_ready]
        ).stdout

        def replace_server_address(config_content: str) -> str:
            if not config_content:
                return ""
            return config_content.replace("127.0.0.1", self.server_ip)

        self.kubeconfig = self.kubeconfig_raw.apply(replace_server_address)

