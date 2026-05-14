#!/usr/bin/env bash
# =============================================================================
# Application Deployment Script for RDV_Pediatrie
# Run this script on the VM to deploy or update the application
# Usage: sudo -u deploy bash deploy-app.sh
# =============================================================================

set -euo pipefail

echo "============================================"
echo " RDV_Pediatrie - Application Deployment"
echo "============================================"

# --- Configuration ---
APP_DIR="/opt/rdv-pediatrie"
REPO_URL="https://github.com/rkihal/RDV_Pediatrie.git"
BRANCH="main"
APP_NAME="rdv-pediatrie"
APP_PORT=3000

# --- Clone or Pull Repository ---
echo "[1/5] Fetching application code..."
if [ -d "$APP_DIR/.git" ]; then
    echo "Repository exists. Pulling latest changes..."
    cd "$APP_DIR"
    git fetch origin
    git reset --hard "origin/$BRANCH"
else
    echo "Cloning repository..."
    git clone --branch "$BRANCH" "$REPO_URL" "$APP_DIR"
    cd "$APP_DIR"
fi

# --- Install Dependencies ---
echo "[2/5] Installing dependencies..."
if [ -f "package.json" ]; then
    npm install --production
    echo "Node.js dependencies installed."
elif [ -f "requirements.txt" ]; then
    pip install -r requirements.txt
    echo "Python dependencies installed."
else
    echo "No dependency file found. Skipping."
fi

# --- Configure Environment ---
echo "[3/5] Configuring environment..."
if [ ! -f ".env" ]; then
    if [ -f "deploy/.env.example" ]; then
        cp deploy/.env.example .env
        echo "Created .env from template. Please edit with actual values!"
        echo "  nano $APP_DIR/.env"
    else
        echo "No .env template found. Skipping."
    fi
else
    echo ".env file already exists."
fi

# --- Start/Restart Application ---
echo "[4/5] Starting application with PM2..."
if pm2 describe "$APP_NAME" > /dev/null 2>&1; then
    echo "Restarting existing PM2 process..."
    pm2 restart "$APP_NAME"
else
    echo "Starting new PM2 process..."
    # Detect the entry point
    if [ -f "app.js" ]; then
        ENTRY="app.js"
    elif [ -f "server.js" ]; then
        ENTRY="server.js"
    elif [ -f "index.js" ]; then
        ENTRY="index.js"
    elif [ -f "src/index.js" ]; then
        ENTRY="src/index.js"
    else
        echo "WARNING: Could not detect entry point. Please start manually."
        ENTRY=""
    fi

    if [ -n "$ENTRY" ]; then
        pm2 start "$ENTRY" --name "$APP_NAME" --env production
    fi
fi

# --- Save PM2 Configuration ---
echo "[5/5] Saving PM2 configuration..."
pm2 save

echo ""
echo "============================================"
echo " Deployment complete!"
echo "============================================"
echo ""
echo " Application status:"
pm2 status
echo ""
echo " Useful commands:"
echo "   pm2 logs $APP_NAME     - View application logs"
echo "   pm2 restart $APP_NAME  - Restart the application"
echo "   pm2 stop $APP_NAME     - Stop the application"
echo ""
