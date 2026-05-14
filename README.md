# RDV_Pediatrie

Pediatric appointment management application.

## Deployment

For full deployment instructions on a cloud VM, see the [Deployment Guide](docs/DEPLOYMENT.md).

### Quick Start

```bash
# 1. Set up the server (run once on a fresh Ubuntu 22.04 VM)
scp -i key.pem deploy/setup-server.sh ubuntu@<VM_IP>:/tmp/
ssh -i key.pem ubuntu@<VM_IP> "sudo bash /tmp/setup-server.sh"

# 2. Deploy the application
scp -i key.pem deploy/deploy-app.sh ubuntu@<VM_IP>:/tmp/
ssh -i key.pem ubuntu@<VM_IP> "sudo -u deploy bash /tmp/deploy-app.sh"
```

### Project Structure

```
deploy/
├── setup-server.sh          # One-time server provisioning script
├── deploy-app.sh            # Application deployment/update script
├── .env.example             # Environment variables template
├── nginx/
│   └── rdv-pediatrie.conf   # Nginx reverse proxy configuration
└── systemd/
    └── rdv-pediatrie.service # Systemd service unit file

.github/workflows/
└── deploy.yml               # CI/CD pipeline (GitHub Actions)

docs/
└── DEPLOYMENT.md            # Full deployment documentation
```