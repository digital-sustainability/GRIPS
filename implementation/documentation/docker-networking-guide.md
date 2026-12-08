# Docker Networking & Deployment Guide

This guide explains how the frontend and backend services communicate in both development and production environments, and how to deploy the application online.

## Table of Contents

1. [Architecture Overview](#architecture-overview)
2. [Development Setup](#development-setup)
3. [Production Setup](#production-setup)
4. [Environment Configuration](#environment-configuration)
5. [Docker Networking Explained](#docker-networking-explained)
6. [Deploying to the Internet](#deploying-to-the-internet)
7. [Best Practices](#best-practices)
8. [Troubleshooting](#troubleshooting)

---

## Architecture Overview

### Development Architecture

```
┌─────────────────────────────────────────────────┐
│              User Browser                        │
└──────────┬────────────────────┬─────────────────┘
           │                    │
           │                    │
     localhost:5173       localhost:5002
           │                    │
           ▼                    ▼
┌──────────────────┐    ┌──────────────────┐
│    Frontend      │    │     Backend      │
│  React + Vite    │───▶│   Flask API      │
│  Port: 5173      │    │   Port: 5002     │
│  Container Name: │    │   Container Name:│
│  rag-frontend    │    │   rag-backend    │
└──────────────────┘    └──────────────────┘
         │                       │
         └───────┬───────────────┘
                 │
         ┌───────▼────────┐
         │  Docker Network │
         │  rag-network    │
         └─────────────────┘
```

**Key Points:**
- Frontend and backend run as separate containers
- Both exposed to host machine (ports 5173 and 5002)
- Direct communication from browser to both services
- CORS enabled on backend for cross-origin requests
- Hot reload enabled for development

### Production Architecture

```
┌─────────────────────────────────────────────────┐
│              User Browser                        │
└──────────────────────┬──────────────────────────┘
                       │
                       │ Port 80/443
                       │ (yourdomain.com)
                       ▼
         ┌─────────────────────────┐
         │   Nginx Reverse Proxy   │
         │   Container: rag-nginx  │
         │   Port: 80, 443         │
         └────────┬────────┬───────┘
                  │        │
         /        │        │  /api/*
                  │        │
                  ▼        ▼
         ┌────────────┐  ┌────────────┐
         │  Frontend  │  │  Backend   │
         │  (nginx)   │  │  (gunicorn)│
         │  Port: 80  │  │  Port: 5000│
         │  NOT       │  │  NOT       │
         │  EXPOSED   │  │  EXPOSED   │
         └────────────┘  └────────────┘
                  │            │
                  └─────┬──────┘
                        │
              ┌─────────▼──────────┐
              │   Docker Network   │
              │   rag-network      │
              └────────────────────┘
```

**Key Points:**
- Single entry point through nginx (port 80/443)
- Frontend and backend NOT exposed to host
- All communication through reverse proxy
- No CORS issues (same domain)
- SSL/HTTPS ready
- Production-optimized builds

---

## Development Setup

### Starting Development Environment

```bash
# From implementation/ directory
docker-compose up

# Or run in background
docker-compose up -d

# View logs
docker-compose logs -f
```

### Access Points

- **Frontend**: http://localhost:5173
- **Backend API**: http://localhost:5002
- **API Health**: http://localhost:5002/api/health

### How It Works

1. **Browser → Frontend (Port 5173)**
   - User accesses React app at `http://localhost:5173`
   - Vite dev server serves the application

2. **Frontend → Backend (Port 5002)**
   - Frontend reads `VITE_API_URL` from `.env` file
   - Makes API calls to `http://localhost:5002/api/*`
   - Backend has CORS enabled to accept requests

3. **Docker Network**
   - Both containers are in `rag-network`
   - Can communicate using service names if needed
   - Example: `http://backend:5002` (from frontend container)

### Configuration Files

**`docker-compose.yml`**
```yaml
services:
  backend:
    ports:
      - "5002:5002"  # host:container
    networks:
      - rag-network
    environment:
      - PORT=5002

  frontend:
    ports:
      - "5173:5173"  # host:container
    networks:
      - rag-network
    environment:
      - VITE_API_URL=http://localhost:5002
    depends_on:
      - backend

networks:
  rag-network:
    driver: bridge
```

**`frontend/.env`**
```bash
VITE_API_URL=http://localhost:5002
```

**`frontend/src/config.js`**
```javascript
const config = {
  apiUrl: import.meta.env.VITE_API_URL || 'http://localhost:5002',
};
```

---

## Production Setup

### Starting Production Environment

```bash
# From implementation/ directory
docker-compose -f docker-compose.prod.yml up --build

# Or run in background
docker-compose -f docker-compose.prod.yml up -d --build
```

### Access Points

- **Application**: http://localhost (port 80)
- **Frontend**: http://localhost/ (served through nginx)
- **Backend API**: http://localhost/api/* (proxied through nginx)

### How It Works

1. **Browser → Nginx (Port 80)**
   - User accesses `http://yourdomain.com`
   - Nginx listens on port 80 (and 443 for HTTPS)

2. **Nginx Routing**
   - Request to `/` → Forward to frontend container
   - Request to `/api/*` → Forward to backend container

3. **Frontend Container**
   - Production build served by nginx
   - Static files optimized and minified
   - Uses relative URL `/api` for backend calls

4. **Backend Container**
   - Runs with gunicorn (production WSGI server)
   - Not exposed to host machine
   - Only accessible through nginx proxy

### Configuration Files

**`docker-compose.prod.yml`**
```yaml
services:
  backend:
    expose:
      - "5000"  # Only exposed to Docker network, NOT host
    networks:
      - rag-network

  frontend:
    expose:
      - "80"  # Only exposed to Docker network, NOT host
    networks:
      - rag-network

  nginx:
    ports:
      - "80:80"    # HTTP
      - "443:443"  # HTTPS
    networks:
      - rag-network
    depends_on:
      - frontend
      - backend
```

**`nginx.conf`**
```nginx
http {
    upstream frontend {
        server frontend:80;
    }

    upstream backend {
        server backend:5000;
    }

    server {
        listen 80;

        # Frontend
        location / {
            proxy_pass http://frontend;
        }

        # Backend API
        location /api/ {
            proxy_pass http://backend/api/;
        }
    }
}
```

---

## Environment Configuration

### Frontend Environment Variables

**Development** (`frontend/.env`)
```bash
VITE_API_URL=http://localhost:5002
```

**Production** (build argument in docker-compose.prod.yml)
```bash
VITE_API_URL=/api
```

### Backend Environment Variables

**Development**
```bash
FLASK_ENV=development
FLASK_DEBUG=1
PORT=5002
```

**Production**
```bash
FLASK_ENV=production
PORT=5000
```

### How Vite Handles Environment Variables

- Only variables prefixed with `VITE_` are exposed to client
- Read with `import.meta.env.VITE_VARIABLE_NAME`
- Embedded at build time (not runtime)
- Different values for dev vs production builds

---

## Docker Networking Explained

### What is a Docker Network?

A Docker network allows containers to communicate with each other while being isolated from the host machine.

### Bridge Network (`rag-network`)

Our application uses a **bridge network**:

```yaml
networks:
  rag-network:
    driver: bridge
```

**Benefits:**
- Containers can communicate using service names
- Isolated from host network (in production)
- Automatic DNS resolution
- Easy to scale and add services

### Service Name Resolution

Within the Docker network, services can reach each other by name:

- `http://backend:5002` - Backend service
- `http://frontend:5173` - Frontend service
- `http://nginx:80` - Nginx service

**Example:** If frontend container wanted to call backend directly (not through browser):
```javascript
// This works INSIDE the container
fetch('http://backend:5002/api/ping')

// This works from browser (development)
fetch('http://localhost:5002/api/ping')
```

### Port Mapping

**Development:**
```yaml
ports:
  - "5002:5002"  # host_port:container_port
```
- Container port 5002 is exposed to host port 5002
- Accessible from browser at `localhost:5002`

**Production:**
```yaml
expose:
  - "5002"  # Only visible to Docker network
```
- Container port 5002 is NOT exposed to host
- Only accessible from other containers in same network

---

## Deploying to the Internet

### Prerequisites

1. A server (AWS EC2, DigitalOcean Droplet, etc.)
2. A domain name (e.g., `myragapp.com`)
3. Docker and Docker Compose installed on server
4. Server firewall allows ports 80 and 443

### Step-by-Step Deployment

#### 1. Set Up Server

```bash
# SSH into your server
ssh user@your-server-ip

# Install Docker
curl -fsSL https://get.docker.com -o get-docker.sh
sudo sh get-docker.sh

# Install Docker Compose
sudo apt-get update
sudo apt-get install docker-compose-plugin

# Clone your repository
git clone https://github.com/yourusername/your-repo.git
cd your-repo/implementation
```

#### 2. Configure DNS

Point your domain to the server's IP address:

```
Type: A Record
Name: @ (or yourdomain.com)
Value: YOUR_SERVER_IP
TTL: 3600
```

Wait for DNS propagation (can take up to 48 hours, usually much faster).

#### 3. Update Nginx Configuration

Edit `nginx.conf`:

```nginx
server {
    listen 80;
    server_name myragapp.com www.myragapp.com;  # Your domain

    # ... rest of config
}
```

#### 4. Run Production Build

```bash
# Build and start services
docker-compose -f docker-compose.prod.yml up -d --build

# Check status
docker-compose -f docker-compose.prod.yml ps

# View logs
docker-compose -f docker-compose.prod.yml logs -f
```

#### 5. Test Deployment

```bash
# From your local machine
curl http://myragapp.com/api/health

# Or visit in browser
http://myragapp.com
```

#### 6. Add SSL/HTTPS (Recommended)

```bash
# Install Certbot
sudo apt-get install certbot python3-certbot-nginx

# Stop nginx container temporarily
docker-compose -f docker-compose.prod.yml stop nginx

# Get SSL certificate
sudo certbot certonly --standalone -d myragapp.com -d www.myragapp.com

# Certificates will be in:
# /etc/letsencrypt/live/myragapp.com/fullchain.pem
# /etc/letsencrypt/live/myragapp.com/privkey.pem
```

Update `docker-compose.prod.yml` to mount SSL certificates:

```yaml
nginx:
  volumes:
    - ./nginx.conf:/etc/nginx/nginx.conf:ro
    - /etc/letsencrypt:/etc/letsencrypt:ro
```

Update `nginx.conf` to enable HTTPS:

```nginx
server {
    listen 443 ssl http2;
    server_name myragapp.com www.myragapp.com;

    ssl_certificate /etc/letsencrypt/live/myragapp.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/myragapp.com/privkey.pem;

    # ... rest of config
}

# Redirect HTTP to HTTPS
server {
    listen 80;
    server_name myragapp.com www.myragapp.com;
    return 301 https://$server_name$request_uri;
}
```

Restart services:

```bash
docker-compose -f docker-compose.prod.yml up -d
```

#### 7. Set Up Auto-Renewal for SSL

```bash
# Test renewal
sudo certbot renew --dry-run

# Add cron job for auto-renewal
sudo crontab -e

# Add this line:
0 0 * * 0 certbot renew --quiet && docker-compose -f /path/to/docker-compose.prod.yml restart nginx
```

---

## Best Practices

### Security

1. **Use HTTPS in production**
   - Always use SSL certificates
   - Redirect HTTP to HTTPS

2. **Environment Variables**
   - Never commit `.env` files
   - Use secrets management in production
   - Different values for dev/staging/prod

3. **Container Isolation**
   - Don't expose backend directly to internet
   - Use reverse proxy (nginx)
   - Only expose necessary ports

4. **Network Security**
   - Use firewall rules
   - Only allow ports 80, 443, and SSH
   - Consider VPC/private networks for databases

### Performance

1. **Production Builds**
   - Use multi-stage Docker builds
   - Minimize image size
   - Use production WSGI server (gunicorn)

2. **Caching**
   - Enable nginx caching for static assets
   - Use CDN for assets if needed

3. **Scaling**
   - Use docker-compose `scale` or Kubernetes
   - Load balancing with multiple backend instances

### Monitoring

1. **Logging**
   - Centralized logging (ELK stack, etc.)
   - Log rotation to prevent disk fill

2. **Health Checks**
   - Implement health check endpoints
   - Use Docker health checks
   - Monitor with tools like Prometheus

3. **Backups**
   - Regular database backups
   - Configuration backups
   - Disaster recovery plan

---

## Troubleshooting

### Frontend Can't Reach Backend

**Symptom:** API calls fail, CORS errors

**Development:**
```bash
# Check backend is running
docker ps | grep backend

# Check backend health
curl http://localhost:5002/api/health

# Check VITE_API_URL
docker exec rag-frontend env | grep VITE_API_URL

# View frontend logs
docker logs rag-frontend -f
```

**Production:**
```bash
# Check nginx is running
docker ps | grep nginx

# Test nginx config
docker exec rag-nginx nginx -t

# View nginx logs
docker logs rag-nginx -f

# Test backend through nginx
curl http://localhost/api/health
```

### Port Already in Use

**Symptom:** Error binding to port

**Solution:**
```bash
# Find what's using the port
lsof -i :5002

# Kill the process
kill -9 <PID>

# Or change port in docker-compose.yml
ports:
  - "5003:5002"  # Use different host port
```

### Container Won't Start

**Check logs:**
```bash
# View container logs
docker logs rag-backend

# Check all containers
docker-compose ps

# Rebuild without cache
docker-compose build --no-cache
```

### Hot Reload Not Working

**Check volumes:**
```bash
# Verify volume mounts
docker inspect rag-frontend | grep -A 10 Mounts

# Ensure correct volumes in docker-compose.yml
volumes:
  - ./frontend:/app
  - /app/node_modules  # This is important!
```

### DNS Not Resolving

**Wait for propagation:**
```bash
# Check DNS propagation
nslookup myragapp.com

# Or use online tools
# https://www.whatsmydns.net/
```

### SSL Certificate Issues

```bash
# Renew certificate manually
sudo certbot renew

# Check certificate expiry
sudo certbot certificates

# Test renewal
sudo certbot renew --dry-run
```

---

## Summary

### Development Mode
- **Purpose:** Local development with hot reload
- **Access:** Direct to each service (5173, 5002)
- **Networking:** Both services exposed to host
- **CORS:** Required and enabled
- **Command:** `docker-compose up`

### Production Mode
- **Purpose:** Optimized for deployment
- **Access:** Single entry point through nginx (port 80/443)
- **Networking:** Only nginx exposed, services isolated
- **CORS:** Not needed (same origin)
- **Command:** `docker-compose -f docker-compose.prod.yml up -d`

### Key Differences

| Aspect | Development | Production |
|--------|-------------|------------|
| Entry Point | Multiple ports | Single port (nginx) |
| Frontend Server | Vite dev server | Nginx (static files) |
| Backend Server | Flask dev | Gunicorn |
| Hot Reload | ✅ Yes | ❌ No |
| Build Optimization | ❌ No | ✅ Yes |
| CORS | ✅ Required | ❌ Not needed |
| SSL/HTTPS | ❌ No | ✅ Yes |
| Exposed Services | Both | Only nginx |

---

## Additional Resources

- [Docker Networking Docs](https://docs.docker.com/network/)
- [Nginx Reverse Proxy Guide](https://docs.nginx.com/nginx/admin-guide/web-server/reverse-proxy/)
- [Let's Encrypt SSL Guide](https://letsencrypt.org/getting-started/)
- [Docker Compose Documentation](https://docs.docker.com/compose/)
- [Vite Environment Variables](https://vitejs.dev/guide/env-and-mode.html)
