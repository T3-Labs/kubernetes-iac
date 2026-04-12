import pulumi
import pulumi_kubernetes as k8s
from pulumi_kubernetes import Provider

class LocalPathProvisioner(pulumi.ComponentResource):
    """
    Deploys the Rancher Local Path Provisioner to provided dynamic storage on single-node clusters.
    """
    def __init__(self, resource_name: str, kubernetes_provider: Provider, opts: pulumi.ResourceOptions = None):
        super().__init__('custom:infrastructure:LocalPathProvisioner', resource_name, None, opts)

        # Deploy using the official manifest
        # We manually define it or use ConfigFile to apply the remote YAML
        # Using ConfigFile is easiest for standard deployments
        
        self.provisioner = k8s.yaml.ConfigFile(
            f"{resource_name}-manifest",
            file="https://raw.githubusercontent.com/rancher/local-path-provisioner/v0.0.26/deploy/local-path-storage.yaml",
            opts=pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)
        )
        
        self.register_outputs({})
