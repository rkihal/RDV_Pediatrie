# Deployment Guide: RDV_Pediatrie on a Cloud VM

This guide describes how to deploy the RDV_Pediatrie application on a virtual machine hosted on a cloud provider.

## Architecture Overview

```
User → DNS → Cloud VM (Public IP)
                 ↓
              Nginx (port 80/443)
                 ↓
           App Server (port 3000)
                 ↓
             Database
```

## Prerequisites

- A cloud provider account (AWS, Azure, GCP, OVH, DigitalOcean, etc.)
- A registered domain name (optional but recommended)
- SSH key pair for server access
- Git installed locally

---

## 1. Provision the Cloud VM

### Recommended Specifications

| Resource | Minimum | Recommended |
|----------|---------|-------------|
| vCPUs    | 1       | 2           |
| RAM      | 2 GB    | 4 GB        |
| Disk     | 20 GB   | 40 GB SSD   |
| OS       | Ubuntu 22.04 LTS | Ubuntu 22.04 LTS |

### Network Configuration

Open the following ports in your cloud security group / firewall:

| Port | Protocol | Purpose |
|------|----------|---------|
| 22   | TCP      | SSH     |
| 80   | TCP      | HTTP    |
| 443  | TCP      | HTTPS   |

### Steps

1. Create a VM instance with Ubuntu 22.04 LTS
2. Assign a static/elastic public IP address
3. Configure the security group with the ports above
4. Download or note your SSH private key

---

## 2. Initial Server Setup

SSH into your new VM:

```bash
ssh -i ~/.ssh/your-key.pem ubuntu@<VM_PUBLIC_IP>
```

Run the automated setup script (included in this repo):

```bash
# Upload and run the setup script
scp -i ~/.ssh/your-key.pem deploy/setup-server.sh ubuntu@<VM_PUBLIC_IP>:/tmp/
ssh -i ~/.ssh/your-key.pem ubuntu@<VM_PUBLIC_IP> "sudo bash /tmp/setup-server.sh"
```

Or perform the steps manually:

```bash
# Update system
sudo apt update && sudo apt upgrade -y

# Create deployment user
sudo adduser --disabled-password --gecos "" deploy
sudo usermod -aG sudo deploy

# Configure firewall
sudo ufw allow OpenSSH
sudo ufw allow 'Nginx Full'
sudo ufw --force enable

# Set timezone
sudo timedatectl set-timezone UTC
```

---

## 3. Install Dependencies

```bash
# Install essential packages
sudo apt install -y git curl wget build-essential

# Install Node.js (using NodeSource)
curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash -
sudo apt install -y nodejs

# Install Nginx
sudo apt install -y nginx

# Install PM2 (process manager)
sudo npm install -g pm2
```

### Optional: Install Database

```bash
# PostgreSQL
sudo apt install -y postgresql postgresql-contrib
sudo systemctl enable postgresql

# Or MongoDB
# curl -fsSL https://www.mongodb.org/static/pgp/server-7.0.asc | sudo gpg --dearmor -o /usr/share/keyrings/mongodb-server-7.0.gpg
# echo "deb [ signed-by=/usr/share/keyrings/mongodb-server-7.0.gpg ] https://repo.mongodb.org/apt/ubuntu jammy/mongodb-org/7.0 multiverse" | sudo tee /etc/apt/sources.list.d/mongodb-org-7.0.list
# sudo apt update && sudo apt install -y mongodb-org
# sudo systemctl enable mongod
```

---

## 4. Clone and Configure the Application

```bash
# Clone the repository
sudo mkdir -p /opt/rdv-pediatrie
sudo chown deploy:deploy /opt/rdv-pediatrie
sudo -u deploy git clone https://github.com/rkihal/RDV_Pediatrie.git /opt/rdv-pediatrie

# Install dependencies
cd /opt/rdv-pediatrie
sudo -u deploy npm install --production

# Configure environment
sudo -u deploy cp deploy/.env.example .env
# Edit .env with your actual values
sudo -u deploy nano .env
```

---

## 5. Set Up the Process Manager

Using PM2:

```bash
cd /opt/rdv-pediatrie

# Start the application
sudo -u deploy pm2 start app.js --name rdv-pediatrie

# Configure auto-start on boot
sudo -u deploy pm2 startup systemd -u deploy --hp /home/deploy
sudo -u deploy pm2 save
```

Alternatively, use the systemd service file provided:

```bash
sudo cp deploy/systemd/rdv-pediatrie.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable rdv-pediatrie
sudo systemctl start rdv-pediatrie
```

---

## 6. Configure Nginx Reverse Proxy

```bash
# Copy the Nginx configuration
sudo cp deploy/nginx/rdv-pediatrie.conf /etc/nginx/sites-available/rdv-pediatrie

# Edit the config to set your domain
sudo nano /etc/nginx/sites-available/rdv-pediatrie

# Enable the site
sudo ln -sf /etc/nginx/sites-available/rdv-pediatrie /etc/nginx/sites-enabled/

# Remove default site (optional)
sudo rm -f /etc/nginx/sites-enabled/default

# Test and reload
sudo nginx -t && sudo systemctl reload nginx
```

---

## 7. Set Up SSL/TLS (HTTPS)

```bash
# Install Certbot
sudo apt install -y certbot python3-certbot-nginx

# Obtain SSL certificate (replace with your domain)
sudo certbot --nginx -d yourdomain.com -d www.yourdomain.com

# Verify auto-renewal
sudo certbot renew --dry-run
```

Certbot will automatically:
- Obtain and install the SSL certificate
- Modify the Nginx configuration to redirect HTTP → HTTPS
- Set up a cron job for automatic renewal

---

## 8. Configure DNS

In your domain registrar or DNS provider:

1. Create an **A record** pointing to your VM's public IP:
   - `yourdomain.com` → `<VM_PUBLIC_IP>`
   - `www.yourdomain.com` → `<VM_PUBLIC_IP>`

2. Wait for DNS propagation (usually 5-30 minutes, up to 48 hours)

---

## 9. CI/CD with GitHub Actions

A GitHub Actions workflow is provided at `.github/workflows/deploy.yml`. It:

1. Runs on pushes to the `main` branch
2. Runs tests
3. SSHs into the VM
4. Pulls the latest code
5. Installs dependencies
6. Restarts the application

### Setup Required Secrets

Add the following secrets in your GitHub repository settings (`Settings → Secrets and variables → Actions`):

| Secret          | Description                        |
|-----------------|------------------------------------|
| `SSH_HOST`      | VM public IP address               |
| `SSH_USER`      | Deployment user (e.g., `deploy`)   |
| `SSH_PRIVATE_KEY` | SSH private key for the deploy user |

---

## 10. Monitoring & Maintenance

### Log Management

```bash
# View application logs (PM2)
pm2 logs rdv-pediatrie

# View Nginx logs
sudo tail -f /var/log/nginx/access.log
sudo tail -f /var/log/nginx/error.log

# View systemd logs
sudo journalctl -u rdv-pediatrie -f
```

### Health Checks

- Set up an uptime monitor (e.g., UptimeRobot, Pingdom) pointing to your domain
- Configure alerts for downtime

### Backups

```bash
# Database backup (PostgreSQL example)
pg_dump -U postgres rdv_pediatrie > /backups/db_$(date +%Y%m%d).sql

# Use cloud provider snapshots for full VM backups
```

### Updates

```bash
# Update OS packages regularly
sudo apt update && sudo apt upgrade -y

# Update application
cd /opt/rdv-pediatrie
git pull origin main
npm install --production
pm2 restart rdv-pediatrie
```

---

## Quick Deploy (Using Provided Scripts)

For a streamlined deployment, use the scripts in the `deploy/` directory:

```bash
# 1. Set up the server (run once)
scp -i key.pem deploy/setup-server.sh ubuntu@<VM_IP>:/tmp/
ssh -i key.pem ubuntu@<VM_IP> "sudo bash /tmp/setup-server.sh"

# 2. Deploy the application
scp -i key.pem deploy/deploy-app.sh ubuntu@<VM_IP>:/tmp/
ssh -i key.pem ubuntu@<VM_IP> "sudo bash /tmp/deploy-app.sh"
```

---

## Troubleshooting

| Issue | Solution |
|-------|----------|
| App not accessible | Check firewall rules, Nginx config, app port |
| 502 Bad Gateway | App not running; check `pm2 status` or `systemctl status rdv-pediatrie` |
| SSL errors | Run `sudo certbot renew` or check certificate expiry |
| Permission denied | Verify file ownership: `chown -R deploy:deploy /opt/rdv-pediatrie` |
| Out of memory | Upgrade VM or add swap: `sudo fallocate -l 2G /swapfile` |
