#!/usr/bin/env bash
# =============================================================================
# Server Setup Script for RDV_Pediatrie
# Run this script on a fresh Ubuntu 22.04 LTS VM as root or with sudo
# Usage: sudo bash setup-server.sh
# =============================================================================

set -euo pipefail

echo "============================================"
echo " RDV_Pediatrie - Server Setup"
echo "============================================"

# --- Configuration ---
DEPLOY_USER="deploy"
APP_DIR="/opt/rdv-pediatrie"
NODE_VERSION="20"
TIMEZONE="UTC"

# --- System Update ---
echo "[1/7] Updating system packages..."
apt update && apt upgrade -y

# --- Create Deploy User ---
echo "[2/7] Creating deployment user..."
if ! id "$DEPLOY_USER" &>/dev/null; then
    adduser --disabled-password --gecos "" "$DEPLOY_USER"
    usermod -aG sudo "$DEPLOY_USER"
    # Allow sudo without password for deploy user
    echo "$DEPLOY_USER ALL=(ALL) NOPASSWD:ALL" > /etc/sudoers.d/$DEPLOY_USER
    chmod 440 /etc/sudoers.d/$DEPLOY_USER
    echo "User '$DEPLOY_USER' created."
else
    echo "User '$DEPLOY_USER' already exists."
fi

# --- Configure Firewall ---
echo "[3/7] Configuring firewall (UFW)..."
apt install -y ufw
ufw default deny incoming
ufw default allow outgoing
ufw allow OpenSSH
ufw allow 'Nginx Full'
ufw --force enable
echo "Firewall configured."

# --- Set Timezone ---
echo "[4/7] Setting timezone to $TIMEZONE..."
timedatectl set-timezone "$TIMEZONE"

# --- Install Node.js ---
echo "[5/7] Installing Node.js $NODE_VERSION.x..."
apt install -y curl wget build-essential
curl -fsSL https://deb.nodesource.com/setup_${NODE_VERSION}.x | bash -
apt install -y nodejs
echo "Node.js $(node --version) installed."
echo "npm $(npm --version) installed."

# --- Install PM2 ---
echo "[6/7] Installing PM2 process manager..."
npm install -g pm2
echo "PM2 $(pm2 --version) installed."

# --- Install Nginx ---
echo "[7/7] Installing Nginx..."
apt install -y nginx
systemctl enable nginx
systemctl start nginx
echo "Nginx installed and running."

# --- Create Application Directory ---
echo "Creating application directory..."
mkdir -p "$APP_DIR"
chown "$DEPLOY_USER":"$DEPLOY_USER" "$APP_DIR"

# --- Install Certbot ---
echo "Installing Certbot for SSL..."
apt install -y certbot python3-certbot-nginx

# --- Add Swap (for low-memory VMs) ---
echo "Adding swap space (2GB)..."
if [ ! -f /swapfile ]; then
    fallocate -l 2G /swapfile
    chmod 600 /swapfile
    mkswap /swapfile
    swapon /swapfile
    echo '/swapfile none swap sw 0 0' >> /etc/fstab
    echo "Swap configured."
else
    echo "Swap already exists."
fi

echo ""
echo "============================================"
echo " Server setup complete!"
echo "============================================"
echo ""
echo " Next steps:"
echo "   1. Copy your SSH public key to the '$DEPLOY_USER' user"
echo "   2. Run the deploy-app.sh script to deploy the application"
echo ""
