from typing import Optional

import pulumi
import pulumi_kubernetes as k8s
from pulumi_kubernetes import Provider


class PodDisruptionBudgets(pulumi.ComponentResource):
    """PDBs for critical stateful services."""

    def __init__(
        self,
        resource_name: str,
        kubernetes_provider: Provider,
        cnpg_namespace: str = "cnpg-database",
        opts: Optional[pulumi.ResourceOptions] = None,
    ) -> None:
        super().__init__("custom:services:PodDisruptionBudgets", resource_name, None, opts)
        prov = pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)

        # PgBouncer RW — at least 1 pod must remain
        k8s.policy.v1.PodDisruptionBudget(
            f"{resource_name}-pgb-rw",
            metadata=k8s.meta.v1.ObjectMetaArgs(
                name="pgb-standalone-rw-pdb", namespace=cnpg_namespace,
            ),
            spec=k8s.policy.v1.PodDisruptionBudgetSpecArgs(
                min_available=1,
                selector=k8s.meta.v1.LabelSelectorArgs(
                    match_labels={"app": "pgb-standalone-rw"},
                ),
            ),
            opts=prov,
        )

        # PgBouncer RO
        k8s.policy.v1.PodDisruptionBudget(
            f"{resource_name}-pgb-ro",
            metadata=k8s.meta.v1.ObjectMetaArgs(
                name="pgb-standalone-ro-pdb", namespace=cnpg_namespace,
            ),
            spec=k8s.policy.v1.PodDisruptionBudgetSpecArgs(
                min_available=1,
                selector=k8s.meta.v1.LabelSelectorArgs(
                    match_labels={"app": "pgb-standalone-ro"},
                ),
            ),
            opts=prov,
        )

        self.register_outputs({})
