# 🔐 Chaves de Acesso aos Serviços - ShopGuard

> **Servidor:** `34.122.172.108`  
> **Atualizado em:** 2026-01-29

---

## 📊 Monitoramento

### Grafana
| Campo | Valor |
|-------|-------|
| **URL** | http://grafana.34.122.172.108.nip.io |
| **Usuário** | `admin` |
| **Senha** | `adminpassword` |

### Traefik Dashboard
| Campo | Valor |
|-------|-------|
| **URL** | http://traefik.34.122.172.108.nip.io/dashboard/ |

---

## 🚀 CI/CD

### ArgoCD
| Campo | Valor |
|-------|-------|
| **URL** | http://argocd.34.122.172.108.nip.io |
| **Usuário** | `admin` |
| **Senha** | `IcMpTCEgmbk4Dizl` |

---

## 🐘 PostgreSQL (StackGres)

### StackGres Admin UI
| Campo | Valor |
|-------|-------|
| **URL** | https://stackgres.34.122.172.108.nip.io |
| **Usuário** | `admin` |
| **Senha** | `admin123` |

### PostgreSQL Cluster
| Campo | Valor |
|-------|-------|
| **Host (interno RW)** | `pg-cluster.my-database.svc.cluster.local` |
| **Host (interno RO)** | `pg-cluster-replicas.my-database.svc.cluster.local` |
| **Host (externo)** | `34.122.172.108` |
| **Porta (interna)** | `5432` |
| **Porta (externa RW)** | `30432` |
| **Porta (externa RO)** | `30433` |
| **Usuário** | `postgres` |
| **Senha** | `8b6a-80b1-4809-8b1` |
| **Database** | `postgres` |

**Connection String (interno):**
```
postgresql://postgres:8b6a-80b1-4809-8b1@pg-cluster.my-database.svc.cluster.local:5432/postgres
```

**Connection String (externo):**
```
postgresql://postgres:8b6a-80b1-4809-8b1@34.122.172.108:30432/postgres
```

---

## 🐇 RabbitMQ

### Management UI
| Campo | Valor |
|-------|-------|
| **URL** | http://rabbitmq.34.122.172.108.nip.io |
| **Usuário** | `admin` |
| **Senha** | `admin123` |

### Conexão AMQP
| Campo | Valor |
|-------|-------|
| **Host (externo)** | `34.122.172.108` |
| **Porta (externa)** | `30465` |
| **Host (interno)** | `rabbitmq-cluster.rabbitmq.svc.cluster.local` |
| **Porta (interna)** | `5672` |
| **Usuário** | `admin` |
| **Senha** | `admin123` |
| **Virtual Host** | `/` |

**Connection String (externo):**
```
amqp://admin:admin123@34.122.172.108:30465/
```

**Connection String (interno):**
```
amqp://admin:admin123@rabbitmq-cluster.rabbitmq.svc.cluster.local:5672/
```

---

## 🔴 Redis

### Redis Insight (UI)
| Campo | Valor |
|-------|-------|
| **URL** | http://redis.34.122.172.108.nip.io |

### Conexão Redis
| Campo | Valor |
|-------|-------|
| **Host (externo)** | `34.122.172.108` |
| **Porta (externa)** | `31989` |
| **Host (interno)** | `redis-standalone.redis.svc.cluster.local` |
| **Porta (interna)** | `6379` |
| **Senha** | *(sem senha)* |

**Connection String (externo):**
```
redis://34.122.172.108:31989
```

**Connection String (interno):**
```
redis://redis-standalone.redis.svc.cluster.local:6379
```

---

## 📦 MinIO (Object Storage)

| Campo | Valor |
|-------|-------|
| **API URL** | http://minio.34.122.172.108.nip.io |
| **Console URL** | http://minio-console.34.122.172.108.nip.io |
| **Access Key** | `WOd6azQvrnHeV9t8` |
| **Secret Key** | `xJBIm4a2SEouHtA4W5CgC3XaTFgI4XXu` |

---

## � ClickHouse

| Campo | Valor |
|-------|-------|
| **Host (externo)** | `34.122.172.108` |
| **Porta HTTP (externa)** | `30123` |
| **Porta Native (externa)** | `30900` |
| **Host (interno)** | `clickhouse.clickhouse.svc.cluster.local` |
| **Porta HTTP (interna)** | `8123` |
| **Porta Native (interna)** | `9000` |
| **Usuário** | `default` |
| **Senha** | `shopguard123` |
| **Database** | `default` ou `shopguard` |

**JDBC URL (DataGrip):**
```
jdbc:clickhouse://34.122.172.108:30123/default
```

**Connection String (interno):**
```
clickhouse://default:shopguard123@clickhouse.clickhouse.svc.cluster.local:9000/default
```

---

## �📡 OpenTelemetry Collector

| Campo | Valor |
|-------|-------|
| **gRPC (interno)** | `otel-collector.monitoring.svc:4317` |
| **gRPC (externo)** | `34.122.172.108:4317` |

---

## 🔧 Kubernetes API

| Campo | Valor |
|-------|-------|
| **API Server** | `https://34.122.172.108:6443` |
| **Kubeconfig** | `kubeconfig_fresh.yaml` |

---

## 📋 Resumo de Portas NodePort

| Serviço | Porta NodePort | Protocolo |
|---------|----------------|-----------|
| ClickHouse HTTP | 30123 | HTTP |
| ClickHouse Native | 30900 | Native |
| RabbitMQ AMQP | 30465 | AMQP |
| RabbitMQ Management | 30928 | HTTP |
| Redis | 31989 | Redis |
| PostgreSQL RW | 30432 | PostgreSQL |
| PostgreSQL RO | 30433 | PostgreSQL |
| Kubernetes API | 6443 | HTTPS |

---

## ⚠️ Notas Importantes

1. **URLs externas** usam o formato `*.34.122.172.108.nip.io` para resolução DNS automática
2. **Conexões internas** devem usar os nomes de serviço do Kubernetes (`.svc.cluster.local`)
3. **StackGres** usa certificado auto-assinado (aceitar no navegador)
4. **Redis** não tem autenticação configurada
