#!/bin/bash
set -e

# Configuration
PYTHON="uv run python"
PULUMI="uv run pulumi"

# Colors
GREEN='\033[0;32m'
RED='\033[0;31m'
NC='\033[0m' # No Color

# Load .env if it exists
if [ -f .env ]; then
    echo -e "${GREEN}📄 Loading .env file...${NC}"
    set -o allexport
    source .env
    set +o allexport
fi

check_env() {
    MISSING=0
    if [ -z "$SERVER_IP" ]; then echo -e "${RED}Error: SERVER_IP is not set${NC}"; MISSING=1; fi
    if [ -z "$SSH_USER" ]; then echo -e "${RED}Error: SSH_USER is not set${NC}"; MISSING=1; fi
    if [ -z "$SSH_PRIVATE_KEY" ]; then echo -e "${RED}Error: SSH_PRIVATE_KEY is not set${NC}"; MISSING=1; fi
    
    if [ $MISSING -eq 1 ]; then
        exit 1
    fi
    echo -e "${GREEN}✅ Environment variables present.${NC}"
}

install() {
    echo -e "${GREEN}📦 Installing dependencies...${NC}"
    uv sync
}

verify() {
    check_env
    echo -e "${GREEN}🔍 Verifying SSH connection...${NC}"
    uv run --with paramiko --with cryptography python verify_ssh.py
}

deploy() {
    verify
    echo -e "${GREEN}🚀 Deploying Infrastructure...${NC}"
    $PULUMI up -y
}

destroy() {
    check_env
    echo -e "${GREEN}💥 Destroying Infrastructure...${NC}"
    $PULUMI destroy -y
}

refresh() {
    check_env
    echo -e "${GREEN}🔄 Refreshing State...${NC}"
    $PULUMI refresh -y
}

# Process arguments
case "$1" in
    install)
        install
        ;;
    verify)
        verify
        ;;
    deploy)
        deploy
        ;;
    destroy)
        destroy
        ;;
    refresh)
        refresh
        ;;
    *)
        echo "Usage: $0 {install|verify|deploy|destroy|refresh}"
        exit 1
esac
