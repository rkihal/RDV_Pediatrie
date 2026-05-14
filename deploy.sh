#!/bin/bash

# =============================================================================
# RDV Pédiatrie - Build & Deploy Script
# =============================================================================
# Usage: ./deploy.sh [options]
# Options:
#   --no-cache    Build without Docker cache
#   --skip-push   Build and tag only, skip push to registry
#   --help        Show this help message
# =============================================================================

set -e  # Exit on error

# -----------------------------------------------------------------------------
# Configuration
# -----------------------------------------------------------------------------
IMAGE_NAME="rdv-pediatre"
IMAGE_TAG="prod"
REGISTRY_IMAGE="mbahria/octoway:rdv"
DOCKERFILE="Dockerfile"

# -----------------------------------------------------------------------------
# Colors for output
# -----------------------------------------------------------------------------
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
NC='\033[0m' # No Color

# -----------------------------------------------------------------------------
# Helper functions
# -----------------------------------------------------------------------------
log_info() {
    echo -e "${BLUE}[INFO]${NC} $1"
}

log_success() {
    echo -e "${GREEN}[SUCCESS]${NC} $1"
}

log_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

log_step() {
    echo -e "${CYAN}[STEP]${NC} $1"
}

show_help() {
    head -12 "$0" | tail -n +2 | sed 's/^# //' | sed 's/^#//'
    exit 0
}

# -----------------------------------------------------------------------------
# Parse arguments
# -----------------------------------------------------------------------------
NO_CACHE=""
SKIP_PUSH=false

for arg in "$@"; do
    case $arg in
        --no-cache)
            NO_CACHE="--no-cache"
            ;;
        --skip-push)
            SKIP_PUSH=true
            ;;
        --help)
            show_help
            ;;
    esac
done

# -----------------------------------------------------------------------------
# Main script
# -----------------------------------------------------------------------------
echo ""
echo "=============================================="
echo "  RDV Pédiatrie - Build & Deploy (Flask)"
echo "=============================================="
echo ""
echo "  Runtime:        Python 3.12 + gunicorn"
echo "  Dockerfile:     ${DOCKERFILE}"
echo "  Target Image:   ${REGISTRY_IMAGE}"
echo "  Platform:       linux/amd64"
echo ""

# Check if Dockerfile exists
if [ ! -f "${DOCKERFILE}" ]; then
    log_error "Dockerfile '${DOCKERFILE}' not found!"
    exit 1
fi

# Step 1: Build
log_step "Step 1/3: Building Docker image for linux/amd64..."
echo ""

docker build --platform linux/amd64 \
    -f ${DOCKERFILE} \
    -t ${IMAGE_NAME}:${IMAGE_TAG} \
    ${NO_CACHE} \
    .

echo ""
log_success "Docker image built successfully!"
echo ""

# Step 2: Tag
log_step "Step 2/3: Tagging image as ${REGISTRY_IMAGE}..."

docker tag ${IMAGE_NAME}:${IMAGE_TAG} ${REGISTRY_IMAGE}

log_success "Image tagged successfully!"
echo ""

# Step 3: Push
if [ "$SKIP_PUSH" = true ]; then
    log_warning "Skipping push (--skip-push flag set)"
else
    log_step "Step 3/3: Pushing to Docker Hub..."
    echo ""

    # Check if logged in to Docker Hub
    if ! docker info 2>/dev/null | grep -q "Username"; then
        log_warning "You may not be logged in to Docker Hub"
        log_info "Run 'docker login' if push fails"
    fi

    docker push ${REGISTRY_IMAGE}

    echo ""
    log_success "Image pushed successfully!"
fi

# Summary
echo ""
echo "=============================================="
echo "  Deployment Complete!"
echo "=============================================="
echo ""
echo "  Local image:    ${IMAGE_NAME}:${IMAGE_TAG}"
echo "  Registry image: ${REGISTRY_IMAGE}"
echo "  Dockerfile:     ${DOCKERFILE}"
echo ""

if [ "$SKIP_PUSH" = false ]; then
    echo "  Pull command:"
    echo "    docker pull ${REGISTRY_IMAGE}"
    echo ""
    echo "  Run command (with env file):"
    echo "    docker run -p 8000:8000 --env-file .env ${REGISTRY_IMAGE}"
    echo ""
fi

echo "  Required environment variables:"
echo "    - DATABASE_URL   (postgresql://user:pass@host:5432/dbname)"
echo "    - SECRET_KEY     (long random string — use: python -c \"import secrets; print(secrets.token_hex(32))\")"
echo ""
