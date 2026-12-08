# Railway Deployment Guide

Complete guide for deploying the Super Fancy RAG System to Railway.app using Docker.

## Prerequisites

- GitHub repository: https://github.com/MA-Niklas-Schmidt/implementation
- Railway account (sign up at https://railway.app)
- Project uses Docker for deployment

## Cost Overview

**Free Trial**: $5 credit (no credit card needed)
- Good for ~500-1000 hours of testing
- Perfect for thesis demonstration

**After Trial**: Pay-as-you-go or Hobby Plan
- Hobby Plan: $5/month (recommended)
- Pay-as-you-go: ~$0.000231/GB-hour

---

## Deployment Architecture

Railway will deploy **2 separate services** from your monorepo:

```
┌─────────────────────────────────────────────┐
│           Railway Project                    │
├─────────────────────────────────────────────┤
│                                              │
│  ┌──────────────────┐  ┌─────────────────┐ │
│  │  Backend Service │  │ Frontend Service│ │
│  │  (Flask API)     │  │ (React/Vite)    │ │
│  │                  │  │                  │ │
│  │  backend-xxx.    │  │  frontend-xxx.  │ │
│  │  railway.app     │  │  railway.app    │ │
│  └──────────────────┘  └─────────────────┘ │
│                                              │
└─────────────────────────────────────────────┘
```

Each service gets its own Railway domain automatically.

---

## Step-by-Step Deployment

### Step 1: Sign Up for Railway

1. Go to https://railway.app
2. Click "Start a New Project"
3. Sign in with GitHub
4. Authorize Railway to access your repositories

### Step 2: Create New Project

1. Click "New Project"
2. Select "Deploy from GitHub repo"
3. Choose your repository: `MA-Niklas-Schmidt/implementation`
4. Railway will detect your project

### Step 3: Deploy Backend Service

1. **Create Backend Service:**
   - Click "+ New Service"
   - Select "GitHub Repo"
   - Choose `MA-Niklas-Schmidt/implementation`

2. **Configure Backend Service:**
   - Service Name: `backend`
   - Root Directory: `backend`
   - Builder: `Dockerfile`

3. **Add Environment Variables:**

   Click on backend service → Variables → Add Variables:

   ```env
   # Required
   SECRET_KEY=<generate-secure-key-32-chars>
   JWT_SECRET_KEY=<generate-secure-key-32-chars>

   # Database
   DATABASE_URL=sqlite:////app/data/app.db

   # JWT Config
   JWT_ACCESS_TOKEN_EXPIRES=900
   JWT_REFRESH_TOKEN_EXPIRES=604800

   # Security
   BCRYPT_LOG_ROUNDS=12

   # CORS (will update after frontend deploys)
   CORS_ORIGINS=*

   # Test User Passwords
   ADMIN_PASSWORD=YourSecureAdminPassword123!
   USER1_PASSWORD=YourSecureUser1Password123!
   USER2_PASSWORD=YourSecureUser2Password123!
   ```

   **Generate secure keys:**
   ```bash
   python -c "import secrets; print(secrets.token_hex(32))"
   python -c "import secrets; print(secrets.token_hex(32))"
   ```

4. **Deploy Backend:**
   - Railway will automatically build and deploy
   - Wait for deployment to complete (~2-3 minutes)
   - Copy the backend URL (e.g., `backend-production-abc123.up.railway.app`)

### Step 4: Deploy Frontend Service

1. **Create Frontend Service:**
   - Click "+ New Service" again
   - Select "GitHub Repo"
   - Choose `MA-Niklas-Schmidt/implementation`

2. **Configure Frontend Service:**
   - Service Name: `frontend`
   - Root Directory: `frontend`
   - Builder: `Dockerfile`

3. **Add Environment Variables:**

   Click on frontend service → Variables → Add Variables:

   ```env
   # API URL - use your backend URL from Step 3
   VITE_API_URL=https://backend-production-abc123.up.railway.app
   ```

   **Important:** Replace `backend-production-abc123.up.railway.app` with your actual backend URL!

4. **Deploy Frontend:**
   - Railway will automatically build and deploy
   - Wait for deployment to complete (~3-5 minutes)
   - Copy the frontend URL (e.g., `frontend-production-xyz789.up.railway.app`)

### Step 5: Update CORS Settings

1. Go back to **Backend Service**
2. Click on **Variables**
3. Update `CORS_ORIGINS`:

   ```env
   CORS_ORIGINS=https://frontend-production-xyz789.up.railway.app
   ```

   **Important:** Use your actual frontend URL, include `https://`, no trailing slash

4. Backend will automatically redeploy with new CORS settings

### Step 6: Initialize Database

1. Click on **Backend Service**
2. Go to **Settings** → **Deployments**
3. Click on the active deployment
4. Click "View Logs"
5. In the service menu, click "•••" → "Open Shell"

6. Run in the shell:
   ```bash
   python scripts/init_db.py
   ```

7. You should see:
   ```
   ✅ Database initialization complete!
   Created 3 users:
     - admin (admin@ragapp.com) - Admin
     - user1 (user1@ragapp.com) - Regular User
     - user2 (user2@ragapp.com) - Regular User
   ```

### Step 7: Test Your Deployment

1. **Test Backend:**
   ```bash
   curl https://backend-production-abc123.up.railway.app/api/health
   ```

   Should return:
   ```json
   {
     "status": "healthy",
     "service": "Super Fancy RAG System Backend",
     "timestamp": "..."
   }
   ```

2. **Test Frontend:**
   - Open `https://frontend-production-xyz789.up.railway.app`
   - You should see the landing page
   - Click "Go to Login"
   - Login with your credentials

3. **Test Login:**
   - Username: `admin`
   - Password: (your ADMIN_PASSWORD from env vars)
   - Should redirect to dashboard

---

## Configuration Summary

After deployment, you'll have:

| Service | URL | Root Directory | Dockerfile |
|---------|-----|----------------|------------|
| Backend | `backend-production-xxx.railway.app` | `/backend` | `backend/Dockerfile` |
| Frontend | `frontend-production-xyz789.railway.app` | `/frontend` | `frontend/Dockerfile` |

---

## Environment Variables Reference

### Backend Service

| Variable | Example | Required | Notes |
|----------|---------|----------|-------|
| SECRET_KEY | `abc123...` | Yes | 32+ chars, use `secrets.token_hex(32)` |
| JWT_SECRET_KEY | `def456...` | Yes | 32+ chars, use `secrets.token_hex(32)` |
| DATABASE_URL | `sqlite:////app/data/app.db` | Yes | SQLite path |
| JWT_ACCESS_TOKEN_EXPIRES | `900` | No | 15 minutes |
| JWT_REFRESH_TOKEN_EXPIRES | `604800` | No | 7 days |
| BCRYPT_LOG_ROUNDS | `12` | No | Password hashing rounds |
| CORS_ORIGINS | `https://frontend-xxx.railway.app` | Yes | Frontend URL |
| ADMIN_PASSWORD | `SecurePass123!` | Yes | Admin user password |
| USER1_PASSWORD | `SecurePass123!` | Yes | Test user 1 password |
| USER2_PASSWORD | `SecurePass123!` | Yes | Test user 2 password |

### Frontend Service

| Variable | Example | Required | Notes |
|----------|---------|----------|-------|
| VITE_API_URL | `https://backend-xxx.railway.app` | Yes | Backend URL (no trailing slash) |

---

## Troubleshooting

### Build Fails

**Backend build fails:**
```bash
# Check logs in Railway dashboard
# Common issues:
# - Missing requirements.txt
# - Python version mismatch
```

**Frontend build fails:**
```bash
# Common issues:
# - Missing package.json
# - Node version mismatch
# - Build memory limit (upgrade to Hobby plan)
```

### CORS Errors

**Error:** `Access to fetch at '...' from origin '...' has been blocked by CORS policy`

**Fix:**
1. Go to Backend Service → Variables
2. Check CORS_ORIGINS matches your frontend URL exactly
3. Include `https://` prefix
4. No trailing slash
5. Redeploy backend

### Login Not Working

**Error:** `Unable to connect to the server`

**Check:**
1. Frontend VITE_API_URL is correct
2. Backend is deployed and healthy
3. CORS_ORIGINS is set correctly
4. Database was initialized

### Database Not Initialized

**Error:** `User not found` or empty database

**Fix:**
```bash
# Open Railway backend shell
python scripts/init_db.py
```

### Service Won't Start

**Check Railway Logs:**
1. Click on service
2. View Logs tab
3. Look for errors

**Common issues:**
- Port binding (Dockerfile now uses $PORT variable)
- Missing environment variables
- Out of memory (upgrade to Hobby plan)

---

## Monitoring & Logs

### View Logs

1. Click on service (Backend or Frontend)
2. Go to "Deployments" tab
3. Click on active deployment
4. View logs in real-time

### Metrics

1. Click on service
2. Go to "Metrics" tab
3. View:
   - CPU usage
   - Memory usage
   - Network traffic

### Set Up Alerts

1. Railway Hobby plan includes alerts
2. Get notified via Discord/Slack/Email
3. Configure in Project Settings

---

## Updating Your Deployment

### Auto-Deploy from GitHub

Railway automatically redeploys when you push to `main`:

```bash
# Make changes locally
git add .
git commit -m "Update feature"
git push origin main

# Railway automatically:
# 1. Detects the push
# 2. Rebuilds affected services
# 3. Redeploys
```

### Manual Redeploy

1. Go to service
2. Click "•••" menu
3. Select "Redeploy"

### Rollback

1. Go to service → Deployments
2. Find previous successful deployment
3. Click "•••" → "Redeploy"

---

## Upgrading to Hobby Plan

### When to Upgrade

- Free credits exhausted
- Need more resources
- Want custom domain
- Need better uptime guarantees

### How to Upgrade

1. Go to Project Settings
2. Click "Upgrade to Hobby"
3. Add payment method
4. Confirm $5/month plan

### Benefits

- Increased resources
- Custom domains
- Priority support
- Better uptime SLA

---

## Adding Custom Domain (Optional)

### Requirements

- Hobby plan ($5/month)
- Domain name (e.g., from Namecheap, Google Domains)

### Steps

1. **Frontend Service:**
   - Settings → Domains
   - Click "Custom Domain"
   - Enter: `yourdomain.com`
   - Add DNS records (shown in Railway)

2. **Backend Service:**
   - Settings → Domains
   - Click "Custom Domain"
   - Enter: `api.yourdomain.com`
   - Add DNS records

3. **Update Environment Variables:**
   - Backend CORS_ORIGINS: `https://yourdomain.com`
   - Frontend VITE_API_URL: `https://api.yourdomain.com`

4. **Railway handles SSL automatically** (via Let's Encrypt)

---

## Cost Monitoring

### Check Usage

1. Go to Account Settings
2. Click "Usage"
3. View current usage and costs

### Set Budget Alerts

1. Account Settings → Billing
2. Set monthly budget limit
3. Get alerts at 50%, 75%, 90%

### Optimize Costs

- Use Free trial for testing
- Upgrade to Hobby for flat $5/month
- Stop services when not needed
- Use smaller service sizes

---

## Security Best Practices

### Environment Variables

- ✅ Never commit `.env` files
- ✅ Use Railway's encrypted variable storage
- ✅ Rotate secrets regularly
- ✅ Use strong passwords (20+ characters)

### Database

- ✅ Regular backups (Railway volumes)
- ✅ Don't expose database ports publicly
- ✅ Use Railway's private networking

### SSL/TLS

- ✅ Railway provides automatic SSL
- ✅ Always use `https://` URLs
- ✅ No mixed content (http + https)

---

## Backup & Recovery

### Database Backup

Railway uses persistent volumes for `/app/data`:

1. **Manual Backup:**
   - Open backend shell
   - Run: `sqlite3 /app/data/app.db ".backup /app/data/backup.db"`
   - Download via SFTP (Hobby plan)

2. **Automated Backups:**
   - Railway automatically backs up volumes
   - Snapshots available in dashboard

### Restore Database

1. Upload backup file
2. Stop backend service
3. Replace database file
4. Start backend service

---

## Support & Resources

**Railway Documentation:**
- https://docs.railway.app

**Discord Community:**
- https://discord.gg/railway

**Status Page:**
- https://status.railway.app

**Pricing:**
- https://railway.app/pricing

---

## Quick Reference

### Common Railway Commands (CLI)

```bash
# Install Railway CLI
npm install -g @railway/cli

# Login
railway login

# Link to project
railway link

# View logs
railway logs

# Open service shell
railway shell

# Deploy
railway up
```

### URLs After Deployment

Update these in your documentation:

```
Frontend: https://frontend-production-xyz789.up.railway.app
Backend: https://backend-production-abc123.up.railway.app
API: https://backend-production-abc123.up.railway.app/api
Health: https://backend-production-abc123.up.railway.app/api/health
```

---

**Last Updated:** 2026-02-27
**Railway Version:** v2
**Deployment Type:** Docker (monorepo)

For issues or questions, check Railway docs or contact the development team.
