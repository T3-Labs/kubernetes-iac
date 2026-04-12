# On-Premise Kubernetes Infrastructure — LGTM Stack

Infraestrutura completa de Kubernetes on-premise com **Observabilidade Total** (LGTM Stack), gerenciamento via **Rancher Dashboard** e arquitetura robusta em camadas, provisionada com **Pulumi** (Python).

## Arquitetura em Camadas

O deploy segue uma hierarquia estrita de dependências em 4 níveis:

```
Level 0: RKE2 Cluster
    │
Level 1: System Layer
    ├── MetalLB (opcional)
    ├── Traefik Ingress
    ├── Cert-Manager (Let's Encrypt)
    └── CNPG Operator
    │
Level 2: Data & Observability
    ├── PostgreSQL HA (CNPG)    ├── Prometheus + Grafana
    ├── PgBouncer (RW/RO)       ├── Loki (Logs)
    ├── MinIO (S3 backups)      ├── Tempo (Traces)
    ├── Redis                   ├── Promtail
    └── RabbitMQ                └── OTel Collector
    │
Level 3: Applications
    ├── ArgoCD (GitOps)
    └── Rancher Dashboard
```

---

## Estrutura do Projeto

```
__main__.py                          # Orquestração principal (~200 linhas)
src/
├── config.py                        # Configuração centralizada (Pulumi + env vars)
├── infrastructure/
│   └── cluster.py                   # Provisionamento RKE2 (SSH ou local)
└── services/
    ├── __init__.py                  # Re-exporta todos os serviços
    ├── base.py                      # Classe base HelmService
    ├── system/                      # Camada 1: Core do cluster
    │   ├── traefik.py               #   Ingress Controller (HTTP/HTTPS/TCP)
    │   ├── metallb.py               #   Load Balancer bare-metal
    │   ├── cert_manager.py          #   Certificados TLS automáticos
    │   └── cnpg_operator.py         #   Operador CloudNativePG
    ├── data/                        # Camada 2: Serviços de dados
    │   ├── postgres.py              #   PostgreSQL HA (CNPG Cluster)
    │   ├── pgbouncer.py             #   Connection pooling (RW/RO)
    │   ├── pgbouncer_hpa.py         #   Auto-scaling do PgBouncer
    │   ├── minio.py                 #   S3-compatible storage (backups)
    │   ├── redis.py                 #   Cache + RedisInsight UI
    │   └── rabbitmq.py              #   Message broker
    ├── observability/               # Camada 2: Stack LGTM
    │   ├── monitoring.py            #   Prometheus + Grafana (kube-prometheus-stack)
    │   ├── monitoring_cnpg.py       #   Alertas e dashboards CNPG
    │   ├── loki.py                  #   Agregação de logs
    │   ├── promtail.py              #   Coletor de logs (DaemonSet)
    │   ├── tempo.py                 #   Tracing distribuído
    │   └── otel_collector.py        #   Gateway OpenTelemetry
    └── apps/                        # Camada 3: Aplicações
        ├── argocd.py                #   GitOps Continuous Delivery
        └── rancher.py               #   Cluster management UI
```

---

## Pre-requisitos

- **Python 3.12+** e **UV** (`curl -LsSf https://astral.sh/uv/install.sh | sh`)
- **Pulumi CLI** (`curl -fsSL https://get.pulumi.com | sh`)
- Acesso **SSH** ao servidor de destino (ou `sudo` local)

---

## Instalação

### 1. Clone e instale dependências

```bash
git clone <repo-url> && cd kubernetes-iac
uv sync
```

### 2. Configure o stack Pulumi

```bash
pulumi stack init dev
```

### 3. Configure variáveis obrigatórias

```bash
pulumi config set install_mode ssh          # ou "local"
pulumi config set server_ip 192.168.2.3
pulumi config set ssh_user andre
pulumi config set --secret ssh_private_key "$(cat ~/.ssh/id_ed25519)"
```

### 4. Configure credenciais (opcional — tem defaults para dev)

Todas as credenciais podem ser sobrescritas via Pulumi secrets ou variáveis de ambiente.
Os defaults existem apenas para facilitar o desenvolvimento local.

```bash
# Credenciais de serviços (use --secret para encriptar)
pulumi config set --secret grafana_admin_password "sua-senha-segura"
pulumi config set --secret redis_password "sua-senha-segura"
pulumi config set --secret rabbitmq_password "sua-senha-segura"
pulumi config set --secret minio_access_key "sua-access-key"
pulumi config set --secret minio_secret_key "sua-secret-key"
pulumi config set --secret rancher_bootstrap_password "sua-senha-segura"

# Credenciais PostgreSQL
pulumi config set --secret cnpg_app_password "senha-app"
pulumi config set --secret cnpg_superuser_password "senha-superuser"
```

Alternativamente, use variáveis de ambiente (veja `.env.sample`):

```bash
cp .env.sample .env
# Edite .env com seus valores
source .env
```

### 5. Opções de rede

```bash
# Modo padrão: Traefik em host network (portas 80/443 direto no nó)
pulumi config set network_mode hostnetwork

# Ou com MetalLB (LoadBalancer externo)
pulumi config set network_mode metallb
pulumi config set metallb_ip_range "192.168.2.240-192.168.2.250"
```

### 6. Deploy

```bash
uv run pulumi up
```

---

## Acesso aos Serviços

Todos os serviços são expostos via **Traefik** usando domínios `nip.io` baseados no IP do servidor.

| Serviço | URL | Credenciais (Default) |
| :--- | :--- | :--- |
| **Rancher** | `https://rancher.<IP>.nip.io` | `admin` / `admin` |
| **Grafana** | `http://grafana.<IP>.nip.io` | `admin` / `adminpassword` |
| **ArgoCD** | `http://argocd.<IP>.nip.io` | `admin` / (ver abaixo) |
| **Traefik Dashboard** | `http://traefik.<IP>.nip.io/dashboard/` | Sem autenticação |
| **RabbitMQ Management** | `http://rabbitmq.<IP>.nip.io` | `user` / `password` |
| **RedisInsight** | `http://redis.<IP>.nip.io` | Sem autenticação |
| **MinIO Console** | `http://minio-console.<IP>.nip.io` | `minioadmin` / `minioadmin` |

### Senha do ArgoCD

```bash
pulumi stack output argocd_admin_password_command | bash
```

### Acessos diretos (NodePort)

| Serviço | Endereço |
| :--- | :--- |
| Redis | `<IP>:30379` |
| RabbitMQ (AMQP) | `<IP>:30672` |
| RabbitMQ (Management) | `<IP>:31672` |
| PgBouncer RW | `<IP>:30442` |
| PgBouncer RO | `<IP>:30443` |

---

## Conexão com PostgreSQL

### Acesso interno (dentro do cluster)

```bash
# Primary (leitura/escrita)
postgresql://appuser:apppassword@pg-cluster-rw.cnpg-database.svc.cluster.local:5432/appdb

# Replicas (somente leitura)
postgresql://appuser:apppassword@pg-cluster-ro.cnpg-database.svc.cluster.local:5432/appdb
```

### Acesso externo (via PgBouncer NodePort)

```bash
# Primary (leitura/escrita)
psql "host=<IP> port=30442 user=appuser password=apppassword dbname=appdb"

# Replicas (somente leitura)
psql "host=<IP> port=30443 user=appuser password=apppassword dbname=appdb"
```

O PgBouncer opera em modo `transaction` com `scram-sha-256`, sem necessidade de TLS no lado do cliente.

---

## Observabilidade (OTel & Logs)

### Traces e Metrics (OpenTelemetry)

Configure o SDK OTel da sua aplicação para apontar ao **OTel Collector**:

| Protocolo | Endpoint interno |
| :--- | :--- |
| **gRPC** | `otel-collector.cnpg-database.svc:4317` |
| **HTTP** | `otel-collector.cnpg-database.svc:4318` |

Exemplo (variável de ambiente):
```bash
OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector.cnpg-database.svc:4317
```

Os traces aparecem automaticamente no **Grafana** (Explore > Tempo).

### Logs (Loki)

Nenhuma configuração necessária na aplicação:

1. Escreva logs para `stdout` / `stderr`
2. O **Promtail** captura automaticamente todos os logs de pods
3. Visualize no **Grafana** (Explore > Loki)
4. Filtre por: `{app="nome-do-seu-deploy"}`

### Dashboards pré-configurados

O Grafana inclui dashboards para:
- **CloudNativePG Details** — status do cluster PostgreSQL
- **PostgreSQL Database** — métricas detalhadas do banco
- **PgBouncer** — métricas de connection pooling
- **MinIO Overview** — uso de storage e performance

---

## Configuração Avançada

### Variáveis CNPG

```bash
pulumi config set cnpg_namespace cnpg-database
pulumi config set cnpg_storage_class local-path
pulumi config set cnpg_volume_size 20Gi
pulumi config set cnpg_instances 3               # Default: 2
pulumi config set cnpg_pg_version 16
pulumi config set cnpg_pooler_replicas 3         # Default: 2
pulumi config set cnpg_hpa_min_replicas 2
pulumi config set cnpg_hpa_max_replicas 10
```

### Customização de serviços Helm

Todos os serviços Helm aceitam `custom_values` para sobrescrever qualquer configuração do chart. Edite diretamente a instanciação do serviço em `__main__.py`.

---

## Troubleshooting

### Cluster inacessível após deploy

O script verifica a prontidão da API (`kubectl get nodes`) antes de liberar o Provider. Se falhar:

```bash
# Verifique o serviço RKE2 no servidor
sudo systemctl status rke2-server
sudo journalctl -u rke2-server -f
```

### Certificados TLS pendentes

```bash
# Verifique o status dos certificados
kubectl get certificates -A
kubectl describe clusterissuer letsencrypt-production

# Use staging para testes (sem rate limits)
pulumi config set letsencrypt_env staging
```

### CNPG Cluster não inicia

```bash
# Verifique o operador
kubectl get pods -n cnpg-system
kubectl logs -n cnpg-system -l app.kubernetes.io/name=cloudnative-pg

# Verifique o cluster
kubectl get cluster -n cnpg-database
kubectl describe cluster pg-cluster-primary -n cnpg-database
```

### PgBouncer sem conexão

```bash
# Verifique os pods
kubectl get pods -n cnpg-database -l app=pgb-standalone-rw

# Teste conectividade interna
kubectl exec -it pgb-standalone-rw-<hash> -n cnpg-database -- pg_isready -h localhost -p 5432
```

### Rancher Dashboard inacessível

```bash
# Verifique o deploy
kubectl get pods -n cattle-system
kubectl logs -n cattle-system -l app=rancher

# Verifique o ingress
kubectl get ingress -n cattle-system
```

---

## Destruir infraestrutura

```bash
uv run pulumi destroy
```

Isso remove todos os recursos na ordem inversa de dependências. O RKE2 é desinstalado via `rke2-uninstall.sh` no servidor remoto.
