# Deployment Guide

Complete guide for deploying the Super Fancy RAG System in various environments.

## Table of Contents

1. [Local Development](#local-development)
2. [Production Deployment](#production-deployment)
3. [Cloud Deployment](#cloud-deployment)
4. [Environment Configuration](#environment-configuration)
5. [Database Management](#database-management)
6. [SSL/TLS Setup](#ssltls-setup)
7. [Troubleshooting](#troubleshooting)

---

## Local Development

### Prerequisites

- Docker 20.10+ and Docker Compose 2.0+
- Git
- (Optional) Node.js 20+ for local frontend development
- (Optional) Python 3.11+ for local backend development

### Quick Start

1. **Clone the repository:**
   ```bash
   git clone <repository-url>
   cd implementation
   ```

2. **Start development environment:**
   ```bash
   docker-compose up -d
   ```

3. **Initialize database (first time only):**
   ```bash
   docker-compose exec backend python scripts/init_db.py
   ```

4. **Access the application:**
   - Frontend: http://localhost:5173
   - Backend: http://localhost:5002
   - Admin login: `admin` / (password from `backend/.env`)

5. **View logs:**
   ```bash
   docker-compose logs -f
   ```

6. **Stop services:**
   ```bash
   docker-compose down
   ```

### Development Workflow

**Code Changes:**
- Both frontend and backend have hot reload enabled
- Changes to code are reflected immediately
- No rebuild needed for code changes

**Dependency Changes:**
```bash
# Backend: requirements.txt changed
docker-compose build backend
docker-compose up -d backend

# Frontend: package.json changed
docker-compose build frontend
docker-compose up -d frontend
```

**Database Reset:**
```bash
# Stop containers
docker-compose down

# Remove database
rm -rf backend/data

# Start and reinitialize
docker-compose up -d
docker-compose exec backend python scripts/init_db.py
```

---

## Production Deployment

### Prerequisites

- Server with Docker and Docker Compose
- Domain name (optional but recommended)
- SSL certificate (Let's Encrypt recommended)

### Deployment Steps

#### 1. Prepare Environment

```bash
# Create production environment file
cp .env.example .env

# Edit with production values
nano .env
```

**Required environment variables:**
```env
# Generate secure keys (32+ characters)
SECRET_KEY=<generate-with-python-secrets>
JWT_SECRET_KEY=<generate-with-python-secrets>

# CORS origins (your domain)
CORS_ORIGINS=https://yourdomain.com

# Token expiration (seconds)
JWT_ACCESS_TOKEN_EXPIRES=900
JWT_REFRESH_TOKEN_EXPIRES=604800

# Security
BCRYPT_LOG_ROUNDS=12
```

**Generate secure keys:**
```bash
python -c "import secrets; print('SECRET_KEY=' + secrets.token_hex(32))"
python -c "import secrets; print('JWT_SECRET_KEY=' + secrets.token_hex(32))"
```

#### 2. Configure Nginx

Edit `nginx.conf` and update:

```nginx
server_name yourdomain.com;  # Change from localhost
```

For SSL/TLS, uncomment and configure the SSL section:

```nginx
listen 443 ssl http2;
ssl_certificate /etc/nginx/ssl/fullchain.pem;
ssl_certificate_key /etc/nginx/ssl/privkey.pem;
```

#### 3. Build and Start Services

```bash
# Build production images
docker-compose -f docker-compose.prod.yml build

# Start services
docker-compose -f docker-compose.prod.yml up -d

# Verify all services are healthy
docker-compose -f docker-compose.prod.yml ps
```

#### 4. Initialize Database

```bash
docker-compose -f docker-compose.prod.yml exec backend python scripts/init_db.py
```

#### 5. Verify Deployment

```bash
# Check health
curl http://localhost/api/health

# Test login (use password from backend/.env)
curl -X POST http://localhost/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username":"admin","password":"your_admin_password"}'
```

#### 6. Monitor Logs

```bash
# All services
docker-compose -f docker-compose.prod.yml logs -f

# Specific service
docker-compose -f docker-compose.prod.yml logs -f nginx
docker-compose -f docker-compose.prod.yml logs -f backend
```

### Production Checklist

- [ ] Generate and set secure SECRET_KEY and JWT_SECRET_KEY
- [ ] Configure CORS_ORIGINS with your domain
- [ ] Set up SSL/TLS certificates
- [ ] Configure nginx with your domain
- [ ] Initialize database
- [ ] Change default admin password
- [ ] Set up database backups
- [ ] Configure firewall (allow 80, 443)
- [ ] Set up monitoring and logging
- [ ] Test all functionality
- [ ] Document admin credentials securely

---

## Cloud Deployment

### AWS EC2

#### 1. Launch EC2 Instance

- **AMI**: Ubuntu 22.04 LTS
- **Instance Type**: t2.small or larger
- **Storage**: 20GB or more
- **Security Group**:
  - Port 22 (SSH)
  - Port 80 (HTTP)
  - Port 443 (HTTPS)

#### 2. Install Docker

```bash
# Connect to instance
ssh -i your-key.pem ubuntu@your-ec2-ip

# Update packages
sudo apt update && sudo apt upgrade -y

# Install Docker
curl -fsSL https://get.docker.com -o get-docker.sh
sudo sh get-docker.sh

# Install Docker Compose
sudo curl -L "https://github.com/docker/compose/releases/latest/download/docker-compose-$(uname -s)-$(uname -m)" -o /usr/local/bin/docker-compose
sudo chmod +x /usr/local/bin/docker-compose

# Add user to docker group
sudo usermod -aG docker $USER
newgrp docker
```

#### 3. Deploy Application

```bash
# Clone repository
git clone <repository-url>
cd implementation

# Set up environment
cp .env.example .env
nano .env  # Configure production values

# Deploy
docker-compose -f docker-compose.prod.yml up -d

# Initialize database
docker-compose -f docker-compose.prod.yml exec backend python scripts/init_db.py
```

#### 4. Configure Domain

- Point your domain's A record to EC2 elastic IP
- Wait for DNS propagation (up to 48 hours)
- Set up SSL/TLS (see SSL/TLS Setup section)

### DigitalOcean Droplet

#### 1. Create Droplet

- **Image**: Ubuntu 22.04 LTS
- **Plan**: Basic ($12/month or higher)
- **Datacenter**: Choose closest to your users
- **Add SSH key**

#### 2. Install Docker

```bash
# Connect to droplet
ssh root@your-droplet-ip

# Install Docker (one-click install available)
curl -fsSL https://get.docker.com -o get-docker.sh
sudo sh get-docker.sh

# Install Docker Compose
sudo curl -L "https://github.com/docker/compose/releases/latest/download/docker-compose-$(uname -s)-$(uname -m)" -o /usr/local/bin/docker-compose
sudo chmod +x /usr/local/bin/docker-compose
```

#### 3. Deploy Application

Same as AWS deployment steps 3-4.

### Google Cloud Platform (GCP)

#### 1. Create VM Instance

```bash
gcloud compute instances create rag-system \
  --image-family=ubuntu-2204-lts \
  --image-project=ubuntu-os-cloud \
  --machine-type=e2-small \
  --boot-disk-size=20GB \
  --tags=http-server,https-server

# Allow HTTP/HTTPS traffic
gcloud compute firewall-rules create allow-http \
  --allow=tcp:80 \
  --target-tags=http-server

gcloud compute firewall-rules create allow-https \
  --allow=tcp:443 \
  --target-tags=https-server
```

#### 2. Connect and Deploy

```bash
# SSH into instance
gcloud compute ssh rag-system

# Install Docker and deploy
# (Same as AWS/DigitalOcean steps)
```

---

## Environment Configuration

### Backend Environment Variables

**Required:**
```env
SECRET_KEY=<random-secret-minimum-32-chars>
JWT_SECRET_KEY=<random-jwt-secret-minimum-32-chars>
```

**Optional (with defaults):**
```env
FLASK_ENV=production
PORT=5000
DATABASE_URL=sqlite:////app/data/app.db
JWT_ACCESS_TOKEN_EXPIRES=900
JWT_REFRESH_TOKEN_EXPIRES=604800
BCRYPT_LOG_ROUNDS=12
CORS_ORIGINS=http://localhost
```

### Frontend Environment Variables

```env
# Development
VITE_API_URL=http://localhost:5002

# Production (with nginx)
VITE_API_URL=/api
```

### Docker Compose Environment Variables

Passed from `.env` file:

```yaml
environment:
  - SECRET_KEY=${SECRET_KEY}
  - JWT_SECRET_KEY=${JWT_SECRET_KEY}
  - CORS_ORIGINS=${CORS_ORIGINS}
```

---

## Database Management

### Backup Database

```bash
# Production
docker-compose -f docker-compose.prod.yml exec backend \
  sqlite3 /app/data/app.db ".backup /app/data/backup-$(date +%Y%m%d).db"

# Copy to host
docker cp rag-backend-prod:/app/data/backup-*.db ./backups/
```

### Restore Database

```bash
# Stop services
docker-compose -f docker-compose.prod.yml stop backend

# Copy backup to container
docker cp ./backups/backup-20260227.db rag-backend-prod:/app/data/restore.db

# Restore
docker-compose -f docker-compose.prod.yml exec backend \
  sqlite3 /app/data/app.db ".restore /app/data/restore.db"

# Start services
docker-compose -f docker-compose.prod.yml start backend
```

### Automated Backups

Create a cron job:

```bash
# Edit crontab
crontab -e

# Add daily backup at 2 AM
0 2 * * * cd /path/to/implementation && docker-compose -f docker-compose.prod.yml exec -T backend sqlite3 /app/data/app.db ".backup /app/data/backup-$(date +\%Y\%m\%d).db"
```

### Migrate to PostgreSQL (Future)

For production with high load, consider PostgreSQL:

1. Update `requirements.txt`:
   ```
   psycopg2-binary==2.9.9
   ```

2. Update `DATABASE_URL`:
   ```env
   DATABASE_URL=postgresql://user:password@db:5432/ragdb
   ```

3. Add PostgreSQL service to `docker-compose.prod.yml`

---

## SSL/TLS Setup

### Option 1: Let's Encrypt (Recommended)

#### 1. Install Certbot

```bash
sudo apt update
sudo apt install certbot
```

#### 2. Stop Nginx temporarily

```bash
docker-compose -f docker-compose.prod.yml stop nginx
```

#### 3. Obtain Certificate

```bash
sudo certbot certonly --standalone -d yourdomain.com

# Certificates will be at:
# /etc/letsencrypt/live/yourdomain.com/fullchain.pem
# /etc/letsencrypt/live/yourdomain.com/privkey.pem
```

#### 4. Update docker-compose.prod.yml

Add volume mount for certificates:

```yaml
nginx:
  volumes:
    - ./nginx.conf:/etc/nginx/nginx.conf:ro
    - /etc/letsencrypt:/etc/nginx/ssl:ro
```

#### 5. Update nginx.conf

Uncomment SSL section:

```nginx
server {
    listen 443 ssl http2;
    server_name yourdomain.com;

    ssl_certificate /etc/nginx/ssl/live/yourdomain.com/fullchain.pem;
    ssl_certificate_key /etc/nginx/ssl/live/yourdomain.com/privkey.pem;

    # ... rest of config
}

# Redirect HTTP to HTTPS
server {
    listen 80;
    server_name yourdomain.com;
    return 301 https://$server_name$request_uri;
}
```

#### 6. Restart Nginx

```bash
docker-compose -f docker-compose.prod.yml up -d nginx
```

#### 7. Auto-Renewal

```bash
# Test renewal
sudo certbot renew --dry-run

# Add to crontab
crontab -e

# Add renewal check (twice daily)
0 0,12 * * * certbot renew --quiet && docker-compose -f /path/to/implementation/docker-compose.prod.yml restart nginx
```

### Option 2: Self-Signed Certificate (Testing Only)

```bash
# Generate certificate
openssl req -x509 -nodes -days 365 -newkey rsa:2048 \
  -keyout ssl/privkey.pem \
  -out ssl/fullchain.pem

# Update docker-compose.prod.yml
volumes:
  - ./ssl:/etc/nginx/ssl:ro
```

**⚠️ Warning:** Self-signed certificates will show browser warnings. Use only for testing.

---

## Scaling and Performance

### Horizontal Scaling

Run multiple backend instances:

```yaml
# docker-compose.prod.yml
backend:
  deploy:
    replicas: 3
```

Update nginx to load balance:

```nginx
upstream backend {
    server backend:5000;
    server backend:5000;
    server backend:5000;
}
```

### Database Optimization

For high traffic:
- Migrate to PostgreSQL
- Add connection pooling
- Implement caching (Redis)
- Add database indexes

### Static File Caching

nginx.conf already includes caching headers for static files.

### Monitoring

Recommended tools:
- **Logs**: ELK Stack (Elasticsearch, Logstash, Kibana)
- **Metrics**: Prometheus + Grafana
- **Uptime**: UptimeRobot, Pingdom
- **Errors**: Sentry

---

## Troubleshooting

### Services Won't Start

```bash
# Check container status
docker-compose -f docker-compose.prod.yml ps

# Check logs
docker-compose -f docker-compose.prod.yml logs backend
docker-compose -f docker-compose.prod.yml logs frontend
docker-compose -f docker-compose.prod.yml logs nginx

# Check configuration
docker-compose -f docker-compose.prod.yml config
```

### Database Errors

```bash
# Check database file
docker-compose -f docker-compose.prod.yml exec backend ls -la /app/data/

# Check permissions
docker-compose -f docker-compose.prod.yml exec backend chmod 666 /app/data/app.db

# Reinitialize database
docker-compose -f docker-compose.prod.yml exec backend python scripts/init_db.py
```

### Nginx Errors

```bash
# Test configuration
docker-compose -f docker-compose.prod.yml exec nginx nginx -t

# Check logs
docker-compose -f docker-compose.prod.yml logs nginx

# Reload configuration
docker-compose -f docker-compose.prod.yml exec nginx nginx -s reload
```

### SSL Certificate Issues

```bash
# Check certificate
openssl x509 -in /etc/letsencrypt/live/yourdomain.com/fullchain.pem -noout -dates

# Renew certificate
sudo certbot renew --force-renewal

# Restart nginx
docker-compose -f docker-compose.prod.yml restart nginx
```

### High Memory Usage

```bash
# Check resource usage
docker stats

# Limit memory in docker-compose.prod.yml
services:
  backend:
    deploy:
      resources:
        limits:
          memory: 512M
```

### Port Already in Use

```bash
# Find process using port
sudo lsof -i :80
sudo lsof -i :443

# Kill process or change port in docker-compose
```

---

## Security Hardening

### Firewall Configuration

```bash
# Ubuntu/Debian (ufw)
sudo ufw allow 22/tcp   # SSH
sudo ufw allow 80/tcp   # HTTP
sudo ufw allow 443/tcp  # HTTPS
sudo ufw enable

# CentOS/RHEL (firewalld)
sudo firewall-cmd --permanent --add-service=ssh
sudo firewall-cmd --permanent --add-service=http
sudo firewall-cmd --permanent --add-service=https
sudo firewall-cmd --reload
```

### SSH Hardening

```bash
# Disable root login
sudo nano /etc/ssh/sshd_config
# Set: PermitRootLogin no

# Use SSH keys only
# Set: PasswordAuthentication no

# Restart SSH
sudo systemctl restart sshd
```

### Docker Security

```bash
# Run containers as non-root user
# Add to Dockerfile:
RUN useradd -m -u 1000 appuser
USER appuser

# Scan for vulnerabilities
docker scan <image-name>
```

### Regular Updates

```bash
# System updates
sudo apt update && sudo apt upgrade -y

# Docker images
docker-compose -f docker-compose.prod.yml pull
docker-compose -f docker-compose.prod.yml up -d
```

---

## Rollback Procedure

### Rollback to Previous Version

```bash
# Stop current version
docker-compose -f docker-compose.prod.yml down

# Checkout previous version
git checkout <previous-commit>

# Restore database backup
docker cp ./backups/backup-20260226.db rag-backend-prod:/app/data/app.db

# Start previous version
docker-compose -f docker-compose.prod.yml up -d
```

### Blue-Green Deployment

1. Deploy new version alongside old
2. Test new version
3. Switch nginx to new version
4. Keep old version for rollback
5. Remove old version after verification

---

## Maintenance

### Regular Tasks

**Daily:**
- [ ] Check service health
- [ ] Review error logs
- [ ] Monitor disk space

**Weekly:**
- [ ] Database backup
- [ ] Review security logs
- [ ] Check for updates

**Monthly:**
- [ ] Update dependencies
- [ ] Review user access
- [ ] Test backup restore
- [ ] Security audit

### Maintenance Mode

To enable maintenance mode, update nginx.conf:

```nginx
# Return 503 for all requests except /health
location / {
    return 503 "System under maintenance";
}
```

---

## Support

For deployment issues:
- Check logs: `docker-compose logs -f`
- Review [README.md](./README.md)
- Check [API_DOCUMENTATION.md](./API_DOCUMENTATION.md)
- Create an issue on GitHub
- Contact the development team

---

**Last Updated:** 2026-02-27
**Version:** 1.0.0
