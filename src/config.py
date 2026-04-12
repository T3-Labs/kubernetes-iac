import os
import secrets
from dataclasses import dataclass
from typing import Optional

import pulumi


_pulumi_config = pulumi.Config()


def _get(key: str, env_var: str, default: str = "") -> str:
    return _pulumi_config.get(key) or os.getenv(env_var) or default


def _get_secret(key: str, env_var: str, default: str = "") -> str:
    secret = _pulumi_config.get_secret(key)
    if secret:
        return secret
    val = os.getenv(env_var)
    if val:
        return val
    if default:
        pulumi.log.warn(
            f"Using default value for '{key}'. "
            f"Set via: pulumi config set --secret {key} <value>"
        )
    return default


def _get_int(key: str, env_var: str, default: int) -> int:
    raw = _pulumi_config.get(key) or os.getenv(env_var)
    if raw:
        try:
            return int(raw)
        except ValueError:
            pulumi.log.warn(f"Invalid integer for '{key}': '{raw}', using default {default}")
    return default


def _validate_private_key(key: str) -> str:
    if not key or "PRIVATE KEY" not in key:
        raise ValueError(
            "ssh_private_key must contain the private key content. "
            "Use: pulumi config set --secret ssh_private_key \"$(cat ~/.ssh/id_rsa)\" "
            "OR export SSH_PRIVATE_KEY=\"$(cat ~/.ssh/id_rsa)\""
        )
    return key.strip()


@dataclass(frozen=True)
class NetworkConfig:
    mode: str
    metallb_ip_range: Optional[str]
    letsencrypt_env: str
    letsencrypt_email: str

    @property
    def metallb_ip_range_list(self) -> list[str]:
        return [self.metallb_ip_range] if self.metallb_ip_range else []


@dataclass(frozen=True)
class CnpgConfig:
    namespace: str
    storage_class: str
    volume_size: str
    instances: int
    pg_version: str
    operator_version: str
    app_user: str
    app_password: str
    db_name: str
    superuser_password: str
    pooler_replicas: int
    pooler_max_conn: int
    pooler_default_size: int
    hpa_target_conns: int
    hpa_min_replicas: int
    hpa_max_replicas: int


@dataclass(frozen=True)
class CredentialsConfig:
    grafana_admin_password: str
    redis_password: str
    rabbitmq_user: str
    rabbitmq_password: str
    rabbitmq_erlang_cookie: str
    minio_access_key: str
    minio_secret_key: str
    rancher_bootstrap_password: str


class ProjectConfig:
    """Centralizes all configuration reading for the project."""

    def __init__(self) -> None:
        self.install_mode = _get("install_mode", "INSTALL_MODE", "ssh")
        self.rke2_version = _get("rke2_version", "RKE2_VERSION", "")
        self.gpu_enabled = _get("gpu_enabled", "GPU_ENABLED", "false").lower() == "true"
        self._load_ssh()
        self.network = self._load_network()
        self.cnpg = self._load_cnpg()
        self.credentials = self._load_credentials()

    # --- SSH / Infra ---

    def _load_ssh(self) -> None:
        if self.install_mode == "local":
            self.server_ip = _get("server_ip", "SERVER_IP", "127.0.0.1")
            self.ssh_user: Optional[str] = None
            self.ssh_private_key: Optional[pulumi.Output] = None
            return

        self.server_ip = _get("server_ip", "SERVER_IP")
        if not self.server_ip:
            raise ValueError(
                "Missing 'server_ip'. "
                "Set via 'pulumi config set server_ip <ip>' or export SERVER_IP=<ip>"
            )

        self.ssh_user = _get("ssh_user", "SSH_USER")
        if not self.ssh_user:
            raise ValueError(
                "Missing 'ssh_user'. "
                "Set via 'pulumi config set ssh_user <user>' or export SSH_USER=<user>"
            )

        ssh_key_secret = _pulumi_config.get_secret("ssh_private_key")
        if ssh_key_secret:
            self.ssh_private_key = ssh_key_secret.apply(_validate_private_key)
        else:
            ssh_key_env = os.getenv("SSH_PRIVATE_KEY")
            if not ssh_key_env:
                raise ValueError(
                    "Missing 'ssh_private_key'. "
                    "Set via 'pulumi config set --secret ssh_private_key ...' "
                    "or export SSH_PRIVATE_KEY=..."
                )
            self.ssh_private_key = pulumi.Output.secret(ssh_key_env).apply(
                _validate_private_key
            )

    # --- Network ---

    @staticmethod
    def _load_network() -> NetworkConfig:
        email = _get("letsencrypt_email", "LETSENCRYPT_EMAIL", "")
        if not email:
            pulumi.log.warn(
                "No 'letsencrypt_email' configured. "
                "Set via: pulumi config set letsencrypt_email <email>"
            )
        return NetworkConfig(
            mode=_get("network_mode", "NETWORK_MODE", "hostnetwork"),
            metallb_ip_range=_get("metallb_ip_range", "METALLB_IP_RANGE") or None,
            letsencrypt_env=_get("letsencrypt_env", "LETSENCRYPT_ENV", "production").lower(),
            letsencrypt_email=email,
        )

    # --- CNPG ---

    @staticmethod
    def _load_cnpg() -> CnpgConfig:
        return CnpgConfig(
            namespace=_get("cnpg_namespace", "CNPG_NAMESPACE", "cnpg-database"),
            storage_class=_get("cnpg_storage_class", "CNPG_STORAGE_CLASS", "local-path"),
            volume_size=_get("cnpg_volume_size", "CNPG_VOLUME_SIZE", "20Gi"),
            instances=_get_int("cnpg_instances", "CNPG_INSTANCES", 2),
            pg_version=_get("cnpg_pg_version", "CNPG_PG_VERSION", "16"),
            operator_version=_get("cnpg_operator_version", "CNPG_OPERATOR_VERSION", "1.28.0"),
            app_user=_get("cnpg_app_user", "CNPG_APP_USER", "appuser"),
            app_password=_get_secret("cnpg_app_password", "CNPG_APP_PASSWORD", "apppassword"),
            db_name=_get("cnpg_db_name", "CNPG_DB_NAME", "appdb"),
            superuser_password=_get_secret(
                "cnpg_superuser_password", "CNPG_SUPERUSER_PASSWORD", "postgrespassword"
            ),
            pooler_replicas=_get_int("cnpg_pooler_replicas", "CNPG_POOLER_REPLICAS", 2),
            pooler_max_conn=_get_int(
                "cnpg_pooler_max_client_conn", "CNPG_POOLER_MAX_CLIENT_CONN", 5000
            ),
            pooler_default_size=_get_int(
                "cnpg_pooler_default_pool_size", "CNPG_POOLER_DEFAULT_POOL_SIZE", 30
            ),
            hpa_target_conns=_get_int(
                "cnpg_hpa_target_connections", "CNPG_HPA_TARGET_CONNECTIONS", 250
            ),
            hpa_min_replicas=_get_int("cnpg_hpa_min_replicas", "CNPG_HPA_MIN_REPLICAS", 2),
            hpa_max_replicas=_get_int("cnpg_hpa_max_replicas", "CNPG_HPA_MAX_REPLICAS", 10),
        )

    # --- Credentials ---

    @staticmethod
    def _load_credentials() -> CredentialsConfig:
        return CredentialsConfig(
            grafana_admin_password=_get_secret(
                "grafana_admin_password", "GRAFANA_ADMIN_PASSWORD", "adminpassword"
            ),
            redis_password=_get_secret("redis_password", "REDIS_PASSWORD", "redispassword"),
            rabbitmq_user=_get("rabbitmq_user", "RABBITMQ_USER", "user"),
            rabbitmq_password=_get_secret(
                "rabbitmq_password", "RABBITMQ_PASSWORD", "password"
            ),
            rabbitmq_erlang_cookie=_get_secret(
                "rabbitmq_erlang_cookie", "RABBITMQ_ERLANG_COOKIE", "secretcookie"
            ),
            minio_access_key=_get_secret(
                "minio_access_key", "MINIO_ACCESS_KEY", "minioadmin"
            ),
            minio_secret_key=_get_secret(
                "minio_secret_key", "MINIO_SECRET_KEY", "minioadmin"
            ),
            rancher_bootstrap_password=_get_secret(
                "rancher_bootstrap_password", "RANCHER_BOOTSTRAP_PASSWORD", "admin"
            ),
        )

    # --- Helpers ---

    def domain(self, service: str) -> str:
        """Generate a nip.io domain for a service."""
        return f"{service}.{self.server_ip}.nip.io"
