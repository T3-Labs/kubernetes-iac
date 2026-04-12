from typing import Optional

import pulumi
import pulumi_kubernetes as k8s
from pulumi_kubernetes import Provider


class NetworkPolicies(pulumi.ComponentResource):
    """Default-deny NetworkPolicies with explicit allow rules per namespace."""

    def __init__(
        self,
        resource_name: str,
        kubernetes_provider: Provider,
        cnpg_namespace: str = "cnpg-database",
        opts: Optional[pulumi.ResourceOptions] = None,
    ) -> None:
        super().__init__("custom:services:NetworkPolicies", resource_name, None, opts)
        prov = pulumi.ResourceOptions(provider=kubernetes_provider, parent=self)

        # Default deny ingress in cnpg namespace
        k8s.networking.v1.NetworkPolicy(
            f"{resource_name}-cnpg-default-deny",
            metadata=k8s.meta.v1.ObjectMetaArgs(
                name="default-deny-ingress", namespace=cnpg_namespace,
            ),
            spec=k8s.networking.v1.NetworkPolicySpecArgs(
                pod_selector=k8s.meta.v1.LabelSelectorArgs(match_labels={}),
                policy_types=["Ingress"],
            ),
            opts=prov,
        )

        # Allow PostgreSQL traffic from PgBouncer
        k8s.networking.v1.NetworkPolicy(
            f"{resource_name}-allow-pgbouncer-to-pg",
            metadata=k8s.meta.v1.ObjectMetaArgs(
                name="allow-pgbouncer-to-postgres", namespace=cnpg_namespace,
            ),
            spec=k8s.networking.v1.NetworkPolicySpecArgs(
                pod_selector=k8s.meta.v1.LabelSelectorArgs(
                    match_labels={"cnpg.io/cluster": "pg-cluster-primary"},
                ),
                ingress=[
                    k8s.networking.v1.NetworkPolicyIngressRuleArgs(
                        from_=[
                            k8s.networking.v1.NetworkPolicyPeerArgs(
                                pod_selector=k8s.meta.v1.LabelSelectorArgs(
                                    match_expressions=[
                                        k8s.meta.v1.LabelSelectorRequirementArgs(
                                            key="app",
                                            operator="In",
                                            values=["pgb-standalone-rw", "pgb-standalone-ro"],
                                        )
                                    ]
                                ),
                            ),
                        ],
                        ports=[k8s.networking.v1.NetworkPolicyPortArgs(port=5432, protocol="TCP")],
                    ),
                ],
                policy_types=["Ingress"],
            ),
            opts=prov,
        )

        # Allow MinIO access from CNPG (backups)
        k8s.networking.v1.NetworkPolicy(
            f"{resource_name}-allow-cnpg-to-minio",
            metadata=k8s.meta.v1.ObjectMetaArgs(
                name="allow-cnpg-to-minio", namespace=cnpg_namespace,
            ),
            spec=k8s.networking.v1.NetworkPolicySpecArgs(
                pod_selector=k8s.meta.v1.LabelSelectorArgs(
                    match_labels={"app": "minio"},
                ),
                ingress=[
                    k8s.networking.v1.NetworkPolicyIngressRuleArgs(
                        from_=[
                            k8s.networking.v1.NetworkPolicyPeerArgs(
                                pod_selector=k8s.meta.v1.LabelSelectorArgs(
                                    match_labels={"cnpg.io/cluster": "pg-cluster-primary"},
                                ),
                            ),
                        ],
                        ports=[k8s.networking.v1.NetworkPolicyPortArgs(port=9000, protocol="TCP")],
                    ),
                ],
                policy_types=["Ingress"],
            ),
            opts=prov,
        )

        # Allow Prometheus scraping everywhere in cnpg namespace
        k8s.networking.v1.NetworkPolicy(
            f"{resource_name}-allow-prometheus-scrape",
            metadata=k8s.meta.v1.ObjectMetaArgs(
                name="allow-prometheus-scrape", namespace=cnpg_namespace,
            ),
            spec=k8s.networking.v1.NetworkPolicySpecArgs(
                pod_selector=k8s.meta.v1.LabelSelectorArgs(match_labels={}),
                ingress=[
                    k8s.networking.v1.NetworkPolicyIngressRuleArgs(
                        from_=[
                            k8s.networking.v1.NetworkPolicyPeerArgs(
                                namespace_selector=k8s.meta.v1.LabelSelectorArgs(
                                    match_labels={"kubernetes.io/metadata.name": "monitoring"},
                                ),
                            ),
                        ],
                    ),
                ],
                policy_types=["Ingress"],
            ),
            opts=prov,
        )

        # Allow Traefik ingress to all services
        k8s.networking.v1.NetworkPolicy(
            f"{resource_name}-allow-traefik-ingress",
            metadata=k8s.meta.v1.ObjectMetaArgs(
                name="allow-traefik-ingress", namespace=cnpg_namespace,
            ),
            spec=k8s.networking.v1.NetworkPolicySpecArgs(
                pod_selector=k8s.meta.v1.LabelSelectorArgs(match_labels={}),
                ingress=[
                    k8s.networking.v1.NetworkPolicyIngressRuleArgs(
                        from_=[
                            k8s.networking.v1.NetworkPolicyPeerArgs(
                                namespace_selector=k8s.meta.v1.LabelSelectorArgs(
                                    match_labels={"kubernetes.io/metadata.name": "traefik"},
                                ),
                            ),
                        ],
                    ),
                ],
                policy_types=["Ingress"],
            ),
            opts=prov,
        )

        # Allow Loki to receive from Promtail
        k8s.networking.v1.NetworkPolicy(
            f"{resource_name}-allow-promtail-to-loki",
            metadata=k8s.meta.v1.ObjectMetaArgs(
                name="allow-promtail-to-loki", namespace=cnpg_namespace,
            ),
            spec=k8s.networking.v1.NetworkPolicySpecArgs(
                pod_selector=k8s.meta.v1.LabelSelectorArgs(
                    match_labels={"app.kubernetes.io/name": "loki"},
                ),
                ingress=[
                    k8s.networking.v1.NetworkPolicyIngressRuleArgs(
                        from_=[
                            k8s.networking.v1.NetworkPolicyPeerArgs(
                                pod_selector=k8s.meta.v1.LabelSelectorArgs(
                                    match_labels={"app.kubernetes.io/name": "promtail"},
                                ),
                            ),
                        ],
                        ports=[k8s.networking.v1.NetworkPolicyPortArgs(port=3100, protocol="TCP")],
                    ),
                ],
                policy_types=["Ingress"],
            ),
            opts=prov,
        )

        # Allow OTel Collector to receive traces
        k8s.networking.v1.NetworkPolicy(
            f"{resource_name}-allow-otel-ingest",
            metadata=k8s.meta.v1.ObjectMetaArgs(
                name="allow-otel-ingest", namespace=cnpg_namespace,
            ),
            spec=k8s.networking.v1.NetworkPolicySpecArgs(
                pod_selector=k8s.meta.v1.LabelSelectorArgs(
                    match_labels={"app.kubernetes.io/name": "opentelemetry-collector"},
                ),
                ingress=[
                    k8s.networking.v1.NetworkPolicyIngressRuleArgs(
                        ports=[
                            k8s.networking.v1.NetworkPolicyPortArgs(port=4317, protocol="TCP"),
                            k8s.networking.v1.NetworkPolicyPortArgs(port=4318, protocol="TCP"),
                        ],
                    ),
                ],
                policy_types=["Ingress"],
            ),
            opts=prov,
        )

        self.register_outputs({})
