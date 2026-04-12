import pulumi

def export_argocd_info(argocd_domain, argocd_namespace):
    pulumi.export("argocd_url", pulumi.Output.from_input(argocd_domain).apply(lambda d: f"http://{d}"))
    pulumi.export(
        "argocd_admin_password_command",
        pulumi.Output.concat(
            "kubectl -n ",
            argocd_namespace,
            " get secret argocd-initial-admin-secret -o jsonpath={.data.password} | base64 -d",
        ),
    )
