# On-Premise Kubernetes Infrastructure "LGTM" Stack

Este projeto provisiona uma infraestrutura completa de Kubernetes on-premise com foco em **Observabilidade Total** (LGTM Stack) e arquitetura robusta em camadas.

## 🏗️ Arquitetura em Camadas

O deploy é orquestrado em estágios rigorosos para garantir estabilidade:

### **Level 0: Infraestrutura**
*   **RKE2**: Cluster Kubernetes certificado pela CNCF.

### **Level 1: System Layer** (Core)
*   **MetalLB**: Load Balancer para Bare Metal.
*   **Traefik**: Ingress Controller (HTTP/HTTPS + TCP Routing).
*   **Cert-Manager**: Gestão automática de certificados TLS (Let's Encrypt).
*   **CNPG Operator**: Operador para Postgres Cloud Native.

### **Level 2: Data & Observability Layer** (LGTM)
*   **Loki**: Banco de dados de Logs (indexação eficiente por labels).
*   **Grafana**: Painel de visualização unificado (Métricas, Logs, Traces).
*   **Tempo**: Backend de Tracing Distribuído.
*   **Prometheus**: Coleta de métricas de infraestrutura e aplicações.
*   **Promtail**: Agente de coleta de logs (envia para Loki).
*   **OpenTelemetry Collector**: Gateway para receber traces e métricas das aplicações.
*   **Redis** & **RabbitMQ**: Serviços de dados auxiliares.
*   **CNPG Cluster**: Cluster PostgreSQL de alta disponibilidade.

### **Level 3: Application Layer**
*   **ArgoCD**: GitOps para Continuous Delivery.
*   **PgBouncer**: Connection Pooler para Postgres (RW/RO split).
*   **KEDA/HPA**: Autoscaling baseado em métricas.

---

## 🚀 Como Usar

### Pré-requisitos
*   **Python 3.12+** e **UV** (`curl -LsSf https://astral.sh/uv/install.sh | sh`)
*   **Pulumi CLI**
*   Acesso **SSH** ao servidor de destino (ou `sudo` local).

### Instalação Simplificada (Via Script)

Se você não tem `make`, use o script `./deploy.sh`:

1.  **Configure o Ambiente**:
    Exporte as variáveis necessárias (ou adicione ao seu `.env`):
    ```bash
    export SERVER_IP="192.168.2.3"
    export SSH_USER="andre"
    export SSH_PRIVATE_KEY="$(cat ~/.ssh/id_rsa)"
    export SSH_PASSPHRASE="sua_senha_aqui" # Opcional
    ```

2.  **Verifique a Conexão**:
    ```bash
    ./deploy.sh verify
    # Se aparecer erro de permissão: chmod +x deploy.sh
    ```

3.  **Instale Dependências e Deploy**:
    ```bash
    ./deploy.sh install
    ./deploy.sh deploy
    ```

### Instalação com Make (Opcional)

Se preferir usar `make`:

### Instalação Manual (Alternativa)

1.  **Clone e Instale Dependências**:
    ```bash
    cd /home/andre/k8s
    uv sync
    ```

2.  **Configurar Variáveis (Pulumi Config)**:
    ```bash
    pulumi config set install_mode local
    pulumi config set install_mode ssh (ou local)
    pulumi config set server_ip 34.122.172.108
    pulumi config set ssh_user andresjc2008
    pulumi config set --secret ssh_private_key "$(cat ~/.ssh/id_ed25519)"
    pulumi config set --secret ssh_passphrase "shopguard"

    pulumi config set --secret ssh_private_key "$(cat ~/.ssh/id_ed25519)"
    ```

3.  **Deploy**:
    ```bash
    uv run pulumi up
    ```

---

## 🌐 Acesso aos Serviços

Todos os serviços são expostos via **Traefik** usando o domínio `nip.io` (baseado no IP do servidor).

| Serviço | URL | Credenciais (Default) |
| :--- | :--- | :--- |
| **Grafana** | `https://grafana.34.122.172.108.nip.io` | `admin` / `adminpassword` |
| **ArgoCD** | `https://argocd.34.122.172.108.nip.io` | `admin` / (Ver comando abaixo) |
| **Traefik** | `http://traefik.34.122.172.108.nip.io/dashboard/` | Acesso livre (interno) |
| **RabbitMQ**| `https://rabbitmq.34.122.172.108.nip.io` | `user` / `password` |
| **Redis** | `https://redis.34.122.172.108.nip.io` | `redispassword` |

### Senha do ArgoCD
```bash
pulumi stack output argocd_admin_password_command | bash
```

---

## 📡 Conexão com Banco de Dados (Postgres)

O acesso externo é roteado via **TCP SNI** na porta **5432**. Você **DEVE** usar SSL (`sslmode=require`) e o hostname correto para o roteamento funcionar.

*   **Escrita (Primary)**: `pg-write.34.122.172.108.nip.io:5432`
*   **Leitura (Replicas)**: `pg-read.34.122.172.108.nip.io:5432`

**Exemplo de conexão:**
```bash
psql "host=pg-write.34.122.172.108.nip.io port=5432 user=appuser password=apppassword sslmode=require dbname=appdb"
```

---

## �️‍♂️ Guia de Observabilidade (OTel & Logs)

Sua aplicação deve ser instrumentada para enviar dados para o cluster.

### 1. Traces & Métricas (OpenTelemetry)
Aponte o SDK da sua aplicação (Python, Java, Node, Go) para o **OTel Collector**:
*   **Endpoint gRPC**: `otel-collector.cnpg-database.svc.cluster.local:4317`
*   **Endpoint HTTP**: `otel-collector.cnpg-database.svc.cluster.local:4318`

> Os traces aparecerão automaticamente no **Grafana** (Explore -> DataSource **Tempo**).

### 2. Logs (Loki)
Não é necessária configuração na aplicação!
*   Basta escrever logs para `stdout` / `stderr`.
*   O **Promtail** captura automaticamente.
*   Visualize no **Grafana** (Explore -> DataSource **Loki**).
*   Filtre por: `{app="nome-do-seu-deploy"}`.

---

## 🐛 Troubleshooting

*   **Erro de SSH (Handshake Failed)**:
    *   Execute `./deploy.sh verify` ou `make verify`.
    *   O script verificará: conectividade, chave correta, e passphrase.
    *   Se usar chave com passphrase, garanta que a variável `SSH_PASSPHRASE` ou config `ssh_passphrase` esteja definida.

*   **Cluster Unreachable**: O script agora possui uma verificação de prontidão (`kubectl get nodes`) antes de liberar o acesso aos Providers. Se falhar, verifique se o serviço `rke2-server` subiu no host.
*   **Certificados Pendentes**: Verifique os logs do Cert-Manager. O ambiente `letsencrypt-production` tem limites de taxa; use `letsencrypt-staging` para testes.
