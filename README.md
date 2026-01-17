# On-Premise Kubernetes Infrastructure with Pulumi

Este projeto provisiona uma infraestrutura completa de Kubernetes on-premise usando RKE2 (Rancher Kubernetes Engine 2), com Traefik como Ingress Controller e ArgoCD para GitOps.

## 📋 Requisitos

- Python 3.12+
- UV (gerenciador de pacotes)
- Pulumi CLI
- Servidor Linux local ou remoto
- Se remoto: acesso SSH com chave e privilégios root ou sudo
- Se local: privilégios sudo sem senha para instalar serviços

## 🏗️ Arquitetura

```
src/
├── infrastructure/
│   └── cluster.py          # Provisionamento do cluster RKE2 (local ou via SSH)
└── services/
    ├── traefik.py          # Ingress Controller
    └── argocd.py           # GitOps CD
```

## 🚀 Instalação

### 1. Instalar UV (se ainda não tiver)

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

### 2. Instalar Pulumi CLI

```bash
curl -fsSL https://get.pulumi.com | sh
```

### 3. Clonar e Configurar o Projeto

```bash
cd /home/andre/k8s
uv sync
```

### 4. Configurar o Pulumi

Inicialize o stack do Pulumi:

```bash
pulumi login --local  # ou use pulumi login para Pulumi Cloud
pulumi stack init dev
```

### 5. Configurar Variáveis Sensíveis

#### Instalação local (mesma máquina)

```bash
pulumi config set install_mode local
pulumi config set server_ip 127.0.0.1  # opcional, default é 127.0.0.1
```

#### Instalação remota (via SSH)

```bash
pulumi config set install_mode ssh
pulumi config set server_ip 192.168.2.3
pulumi config set ssh_user root
pulumi config set --secret ssh_private_key "$(cat ~/.ssh/id_rsa)"
```

**Nota:** Se usar um usuário diferente de `root`, certifique-se de que ele tenha privilégios sudo sem senha para os comandos de instalação.

## 📦 Deploy

Execute o provisionamento completo:

```bash
pulumi up
```

O Pulumi irá:
1. Conectar via SSH (modo ssh) ou executar localmente (modo local)
2. Instalar e configurar o RKE2
3. Recuperar o kubeconfig
4. Instalar o Traefik Ingress Controller
5. Instalar o ArgoCD

## 🔍 Verificação

Após o deploy, você pode verificar os recursos:

```bash
# Ver as saídas exportadas
pulumi stack output

# Salvar o kubeconfig localmente
pulumi stack output kubeconfig > ~/.kube/config-onprem

# Testar conexão
export KUBECONFIG=~/.kube/config-onprem
kubectl get nodes
kubectl get pods -A
```

## 🌐 Acessar Serviços

### Traefik Dashboard

```bash
kubectl port-forward -n traefik $(kubectl get pods -n traefik -l app.kubernetes.io/name=traefik -o name) 9000:9000
# Acesse: http://localhost:9000/dashboard/
```

### ArgoCD

```bash
# Obter senha inicial do admin
kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath="{.data.password}" | base64 -d

# Port-forward para acessar a UI
kubectl port-forward svc/argocd-gitops-release-server -n argocd 8080:443
# Acesse: https://localhost:8080
# Usuário: admin
# Senha: (obtida no comando acima)
```

## 🧹 Destruir Infraestrutura

Para remover todos os recursos:

```bash
pulumi destroy
```

**Atenção:** Isso irá desinstalar o RKE2 do servidor, mas alguns arquivos de configuração podem permanecer em `/etc/rancher/rke2/`.

## 🔧 Customização

### Traefik

Edite `src/services/traefik.py` para modificar valores do Helm chart:

```python
custom_values = {
    "deployment": {
        "replicas": 3
    }
}
```

### ArgoCD

Edite `src/services/argocd.py` para customizar a instalação:

```python
custom_values = {
    "server": {
        "replicas": 2
    }
}
```

## 📚 Componentes

### RKE2 (Rancher Kubernetes Engine 2)

- Distribuição Kubernetes certificada pela CNCF
- Totalmente compatível com upstream Kubernetes
- Runtime: containerd
- Sem limitações do K3s

### Traefik

- Ingress Controller moderno
- Suporte nativo a HTTP/2, gRPC, WebSocket
- Descoberta automática de serviços
- Dashboard integrado

### ArgoCD

- GitOps continuous delivery
- Sincronização automática com repositórios Git
- UI web intuitiva
- Suporte a Helm, Kustomize, Jsonnet

## 🐛 Troubleshooting

### Erro de conexão SSH (modo ssh)

Verifique se:
- O servidor está acessível na rede
- A chave SSH está correta
- O usuário tem permissões adequadas

### RKE2 não inicia

```bash
sudo journalctl -u rke2-server -f
```

### Pods não iniciam

```bash
kubectl get events -A --sort-by='.lastTimestamp'
kubectl logs -n <namespace> <pod-name>
```

## 📝 Licença

MIT
