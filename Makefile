# Configuration
PYTHON := uv run python
PULUMI := uv run pulumi

# Default target
.PHONY: all
all: help

# Verify Environment Variables
.PHONY: check-env
check-env:
	@if [ -z "$$SERVER_IP" ]; then echo "Error: SERVER_IP is not set"; exit 1; fi
	@if [ -z "$$SSH_USER" ]; then echo "Error: SSH_USER is not set"; exit 1; fi
	@if [ -z "$$SSH_PRIVATE_KEY" ]; then echo "Error: SSH_PRIVATE_KEY is not set"; exit 1; fi
	@echo "✅ Environment variables present."

# Setup
.PHONY: install
install: ## Install dependencies
	@echo "📦 Installing dependencies..."
	uv sync

# Verification
.PHONY: verify
verify: check-env ## Verify SSH connection
	@echo "🔍 Verifying SSH connection..."
	uv run --with paramiko --with cryptography python verify_ssh.py

# Deployment
.PHONY: deploy
deploy: verify ## Run Pulumi Up
	@echo "🚀 Deploying Infrastructure..."
	$(PULUMI) up -y

# Destroy
.PHONY: destroy
destroy: check-env ## Destroy Infrastructure
	@echo "💥 Destroying Infrastructure..."
	$(PULUMI) destroy -y

# Refresh
.PHONY: refresh
refresh: check-env ## Refresh Pulumi State
	@echo "🔄 Refreshing State..."
	$(PULUMI) refresh -y

.PHONY: help
help: ## Show this help message
	@echo "Usage: make [target]"
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}'
