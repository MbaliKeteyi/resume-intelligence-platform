# Resume Intelligence Platform - Deployment Guide

**Document Version:** 1.0
**Last Updated:** 2024
**Status:** ✅ PRODUCTION-READY

---

## Table of Contents

1. [Quick Start](#quick-start)
2. [Local Development Setup](#local-development-setup)
3. [Docker & Docker Compose](#docker--docker-compose)
4. [VPS Deployment](#vps-deployment)
5. [Cloud Deployment](#cloud-deployment)
6. [Production Hardening](#production-hardening)
7. [Monitoring & Maintenance](#monitoring--maintenance)
8. [Troubleshooting](#troubleshooting)

---

## Quick Start

### Option 1: Docker Compose (Recommended for Quick Testing)

```bash
# Clone repository
git clone https://github.com/your-org/resume-intelligence-platform.git
cd resume-intelligence-platform

# Start all services (API, DB, Cache, ES, ChromaDB, Workers)
docker-compose up -d

# Wait for services to start (~30 seconds)
sleep 30

# Run database migrations
docker-compose exec api alembic upgrade head

# Verify health
curl http://localhost:8000/health

# Access API
open http://localhost:8000/docs  # Swagger UI

# View logs
docker-compose logs -f api
```

**Services Running:**
- API: http://localhost:8000
- PostgreSQL: localhost:5432
- Redis: localhost:6379
- Elasticsearch: http://localhost:9200
- ChromaDB: http://localhost:8001

### Option 2: Local Development (Python)

```bash
# Install Python 3.11+
python --version  # Should be 3.11 or later

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Download spaCy model
python -m spacy download en_core_web_lg

# Configure environment
cp .env.example .env
# Edit .env - set DATABASE_URL to localhost:5432, etc.

# Start PostgreSQL, Redis, Elasticsearch locally
# Option A: Use Docker for services only
docker run -d -p 5432:5432 -e POSTGRES_PASSWORD=resume_pass postgres:15
docker run -d -p 6379:6379 redis:7
docker run -d -p 9200:9200 -e discovery.type=single-node docker.elastic.co/elasticsearch/elasticsearch:8.10.0

# Run migrations
alembic upgrade head

# Start API server
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# In separate terminal: Start Celery worker
celery -A app.worker.celery_app worker --loglevel=info

# In another terminal: Start Celery Beat
celery -A app.worker.celery_app beat --loglevel=info
```

---

## Local Development Setup

### Prerequisites

- **Python:** 3.11 or later
- **PostgreSQL:** 12 or later (or Docker)
- **Redis:** 6.0 or later (or Docker)
- **Git:** For version control
- **Docker:** (Optional, for containerized services)

### Step 1: Clone & Setup

```bash
git clone https://github.com/your-org/resume-intelligence-platform.git
cd resume-intelligence-platform

# Create virtual environment
python -m venv venv
source venv/bin/activate

# Upgrade pip
pip install --upgrade pip setuptools wheel
```

### Step 2: Install Dependencies

```bash
pip install -r requirements.txt

# Download ML models (first time only, ~1.5GB)
python -m spacy download en_core_web_lg
```

### Step 3: Configure Environment

```bash
# Copy example and customize
cp .env.example .env

# Edit .env with your settings
nano .env  # or your favorite editor
```

**Development .env Template:**
```env
APP_ENV=development
DEBUG=True
SECRET_KEY=dev-secret-key-min-32-chars-here-for-testing

DATABASE_URL=postgresql+asyncpg://resume_user:resume_pass@localhost:5432/resume_intelligence
REDIS_URL=redis://localhost:6379/0
CELERY_BROKER_URL=redis://localhost:6379/1
CELERY_RESULT_BACKEND=redis://localhost:6379/2

ELASTICSEARCH_URL=http://localhost:9200
CHROMA_HOST=localhost
CHROMA_PORT=8001
```

### Step 4: Start Local Services

**Using Docker (Easiest):**
```bash
# Start PostgreSQL, Redis, Elasticsearch, ChromaDB
docker-compose -f docker-compose.services.yml up -d

# Verify services are running
sleep 10
curl http://localhost:9200/_cluster/health
redis-cli ping
```

**Or install locally:**
- Install PostgreSQL from postgresql.org
- Install Redis from redis.io
- Install Elasticsearch from elastic.co
- For ChromaDB: `pip install chromadb` and run as service

### Step 5: Initialize Database

```bash
# Run migrations
alembic upgrade head

# Verify tables created
psql -U resume_user -d resume_intelligence -c "\dt"
```

### Step 6: Start Development Server

```bash
# Terminal 1: FastAPI server
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# Terminal 2: Celery worker
celery -A app.worker.celery_app worker --loglevel=info

# Terminal 3: Celery Beat (scheduler)
celery -A app.worker.celery_app beat --loglevel=info

# Terminal 4: Watch logs (optional)
tail -f logs/app.log
```

### Step 7: Test the Setup

```bash
# Health check
curl http://localhost:8000/health
# Expected: 200 OK with {"status": "healthy", ...}

# API documentation
open http://localhost:8000/docs

# Create test user
curl -X POST http://localhost:8000/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email": "test@example.com", "password": "TestPass123!"}'
```

---

## Docker & Docker Compose

### Building the Docker Image

```bash
# Build locally
docker build -t resume-intelligence:latest .

# Build for specific platform (e.g., ARM64 for Apple Silicon)
docker build --platform linux/arm64 -t resume-intelligence:latest .

# Build and tag for registry
docker build -t your-registry.azurecr.io/resume-intelligence:latest .
```

### Docker Image Details

**Base Image:** `python:3.11-slim` (150MB base)
**Total Image Size:** ~1.5GB (includes models)

**Layers:**
1. System dependencies (gcc, postgresql-client, tesseract-ocr)
2. Python dependencies (pip install -r requirements.txt)
3. Application code

### Using Docker Compose

```bash
# Start all services
docker-compose up -d

# View specific service logs
docker-compose logs -f api
docker-compose logs -f postgres
docker-compose logs celery-worker-1

# Stop services
docker-compose stop

# Remove containers (keep volumes)
docker-compose down

# Remove everything including volumes
docker-compose down -v

# Restart specific service
docker-compose restart api

# Scale workers
docker-compose up -d --scale celery-worker=5
```

### Docker Compose Services

**docker-compose.yml Structure:**

```yaml
version: '3.8'

services:
  # API Server
  api:
    build: .
    ports:
      - "8000:8000"
    environment:
      - DATABASE_URL=postgresql+asyncpg://...
      # ... all config from .env
    depends_on:
      - postgres
      - redis
      - elasticsearch
      - chromadb
    volumes:
      - ./app:/app/app  # Hot reload
      - upload_data:/tmp/uploads

  # PostgreSQL Database
  postgres:
    image: postgres:15
    environment:
      - POSTGRES_USER=resume_user
      - POSTGRES_PASSWORD=resume_pass
      - POSTGRES_DB=resume_intelligence
    volumes:
      - postgres_data:/var/lib/postgresql/data
    ports:
      - "5432:5432"

  # Redis Cache & Queue
  redis:
    image: redis:7
    ports:
      - "6379:6379"
    volumes:
      - redis_data:/data

  # Elasticsearch (Full-text search)
  elasticsearch:
    image: docker.elastic.co/elasticsearch/elasticsearch:8.10.0
    environment:
      - discovery.type=single-node
      - xpack.security.enabled=false
    ports:
      - "9200:9200"
    volumes:
      - elasticsearch_data:/usr/share/elasticsearch/data

  # ChromaDB (Vector database)
  chromadb:
    image: ghcr.io/chroma-core/chroma:latest
    ports:
      - "8001:8000"
    volumes:
      - chromadb_data:/data

  # Celery Workers
  celery-worker-1:
    build: .
    command: celery -A app.worker.celery_app worker --loglevel=info
    depends_on:
      - redis
      - postgres
    environment:
      - CELERY_BROKER_URL=redis://redis:6379/1

  celery-worker-2:
    build: .
    command: celery -A app.worker.celery_app worker --loglevel=info
    depends_on:
      - redis
      - postgres

  # Celery Beat (Scheduler)
  celery-beat:
    build: .
    command: celery -A app.worker.celery_app beat --loglevel=info
    depends_on:
      - redis
      - postgres

volumes:
  postgres_data:
  redis_data:
  elasticsearch_data:
  chromadb_data:
  upload_data:
```

---

## VPS Deployment

### Prerequisites

- **VPS:** Ubuntu 20.04 LTS or later (2GB+ RAM, 2+ CPU cores)
- **Domain:** (Optional but recommended)
- **SSL Certificate:** (Required for production)

### Step 1: Server Setup

```bash
# Connect to VPS
ssh root@your-vps-ip

# Update system
apt-get update && apt-get upgrade -y

# Install Docker and Docker Compose
curl -fsSL https://get.docker.com -o get-docker.sh
sh get-docker.sh

# Install Docker Compose
sudo curl -L "https://github.com/docker/compose/releases/download/v2.20.0/docker-compose-$(uname -s)-$(uname -m)" \
  -o /usr/local/bin/docker-compose
sudo chmod +x /usr/local/bin/docker-compose

# Verify installation
docker --version
docker-compose --version
```

### Step 2: Clone Application

```bash
# Create app directory
mkdir -p /opt/resume-intelligence
cd /opt/resume-intelligence

# Clone repository
git clone https://github.com/your-org/resume-intelligence-platform.git .

# Set permissions
chown -R ubuntu:ubuntu /opt/resume-intelligence
```

### Step 3: Configure Environment

```bash
# Copy and configure .env for production
sudo nano .env

# Critical production settings:
APP_ENV=production
DEBUG=False
SECRET_KEY=$(openssl rand -base64 32)  # Generate strong key

# Use production database (RDS, Azure Database, etc.)
DATABASE_URL=postgresql+asyncpg://user:pass@prod-db-host:5432/resume_intelligence

# Use managed Redis
REDIS_URL=redis://prod-redis-host:6379/0

# Use managed Elasticsearch
ELASTICSEARCH_URL=https://prod-es-host:9200

# File storage (S3, Azure Blob, etc.)
# AWS_S3_BUCKET=resume-intelligence-uploads
# AWS_REGION=us-east-1
```

### Step 4: SSL/TLS Setup

**Using Let's Encrypt with nginx reverse proxy:**

```bash
# Install nginx
apt-get install -y nginx certbot python3-certbot-nginx

# Create nginx config
sudo nano /etc/nginx/sites-available/resume-intelligence
```

**Nginx Configuration:**
```nginx
server {
    listen 80;
    server_name your-domain.com;
    
    location /.well-known/acme-challenge/ {
        root /var/www/certbot;
    }
    
    location / {
        return 301 https://$server_name$request_uri;
    }
}

server {
    listen 443 ssl http2;
    server_name your-domain.com;
    
    ssl_certificate /etc/letsencrypt/live/your-domain.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/your-domain.com/privkey.pem;
    
    # Security headers
    add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;
    add_header X-Content-Type-Options "nosniff" always;
    add_header X-Frame-Options "DENY" always;
    
    # Proxy to API
    location / {
        proxy_pass http://localhost:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        
        # WebSocket support (if using)
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
    }
}
```

**Enable and obtain certificate:**
```bash
# Enable site
sudo ln -s /etc/nginx/sites-available/resume-intelligence /etc/nginx/sites-enabled/

# Get SSL certificate
sudo certbot certonly --webroot -w /var/www/certbot \
  -d your-domain.com --agree-tos -n

# Test and reload
sudo nginx -t
sudo systemctl reload nginx

# Auto-renewal
sudo systemctl enable certbot.timer
```

### Step 5: Start Services

```bash
# Start Docker Compose
docker-compose -f docker-compose.yml up -d

# Verify all services running
docker-compose ps

# Check API is responsive
curl -k https://your-domain.com/health
```

### Step 6: Monitoring & Maintenance

```bash
# View logs
docker-compose logs -f api

# Monitor performance
docker stats

# Backup database daily
docker-compose exec postgres pg_dump -U resume_user resume_intelligence | \
  gzip > /backups/db-$(date +%Y%m%d).sql.gz

# Set up automated backups via cron
crontab -e
# Add: 0 2 * * * /opt/resume-intelligence/backup.sh
```

---

## Cloud Deployment

### AWS (ECS/Fargate)

**Architecture:**
- ECS Fargate for API (auto-scaling)
- RDS PostgreSQL (managed)
- ElastiCache Redis
- S3 for uploads
- ECR for image registry

```bash
# Push image to ECR
aws ecr get-login-password --region us-east-1 | \
  docker login --username AWS --password-stdin <your-account-id>.dkr.ecr.us-east-1.amazonaws.com

docker tag resume-intelligence:latest \
  <your-account-id>.dkr.ecr.us-east-1.amazonaws.com/resume-intelligence:latest

docker push <your-account-id>.dkr.ecr.us-east-1.amazonaws.com/resume-intelligence:latest
```

### Azure Container Instances

**Architecture:**
- ACI for containerized API
- Azure Database for PostgreSQL
- Azure Cache for Redis
- Azure Blob Storage for uploads

```bash
# Create resource group
az group create --name resume-intelligence --location eastus

# Create container registry
az acr create --resource-group resume-intelligence \
  --name resumeintelligenceacr --sku Basic

# Build and push
az acr build --registry resumeintelligenceacr --image resume-intelligence:latest .

# Deploy to ACI (via docker compose or Bicep templates)
az container create --resource-group resume-intelligence \
  --name resume-intelligence-api \
  --image resumeintelligenceacr.azurecr.io/resume-intelligence:latest \
  --cpu 2 --memory 4
```

### Google Cloud Run

**Deployment:**
```bash
# Build and push to Artifact Registry
gcloud builds submit --tag gcr.io/your-project/resume-intelligence

# Deploy
gcloud run deploy resume-intelligence \
  --image gcr.io/your-project/resume-intelligence \
  --platform managed \
  --region us-central1 \
  --set-env-vars DATABASE_URL=... \
  --memory 2Gi \
  --cpu 2
```

### Kubernetes (Self-managed or EKS/AKS/GKE)

**manifests/deployment.yaml:**
```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: resume-intelligence-api
spec:
  replicas: 3
  strategy:
    type: RollingUpdate
    rollingUpdate:
      maxSurge: 1
      maxUnavailable: 0
  selector:
    matchLabels:
      app: resume-intelligence
  template:
    metadata:
      labels:
        app: resume-intelligence
    spec:
      containers:
      - name: api
        image: your-registry/resume-intelligence:latest
        ports:
        - containerPort: 8000
        env:
        - name: DATABASE_URL
          valueFrom:
            secretKeyRef:
              name: app-secrets
              key: database-url
        livenessProbe:
          httpGet:
            path: /health
            port: 8000
          initialDelaySeconds: 30
          periodSeconds: 10
        readinessProbe:
          httpGet:
            path: /health/ready
            port: 8000
          initialDelaySeconds: 5
          periodSeconds: 5
        resources:
          requests:
            cpu: 500m
            memory: 512Mi
          limits:
            cpu: 1000m
            memory: 1Gi
---
apiVersion: v1
kind: Service
metadata:
  name: resume-intelligence
spec:
  selector:
    app: resume-intelligence
  type: LoadBalancer
  ports:
  - protocol: TCP
    port: 80
    targetPort: 8000
```

**Deploy to Kubernetes:**
```bash
# Create secrets
kubectl create secret generic app-secrets \
  --from-literal=database-url=postgresql+asyncpg://...

# Create ConfigMap for non-sensitive config
kubectl create configmap app-config \
  --from-file=.env

# Deploy
kubectl apply -f manifests/deployment.yaml
kubectl apply -f manifests/workers.yaml
kubectl apply -f manifests/beat.yaml

# Scale
kubectl scale deployment resume-intelligence-api --replicas=5

# Monitor
kubectl logs -f deployment/resume-intelligence-api
kubectl get pods -l app=resume-intelligence
```

---

## Production Hardening

### Security

1. **Environment Variables**
   ```bash
   # Use secrets manager (not .env in production)
   AWS Secrets Manager / Azure Key Vault / HashiCorp Vault
   ```

2. **Database Security**
   ```sql
   -- Use RLS (Row-Level Security) if available
   ALTER TABLE resumes ENABLE ROW LEVEL SECURITY;
   CREATE POLICY user_resume_access ON resumes
     USING (owner_id = current_user_id);
   ```

3. **Rate Limiting**
   ```python
   # In production, increase or use reverse proxy
   RATE_LIMIT_PER_MINUTE=100
   RATE_LIMIT_BURST=50
   ```

4. **CORS Configuration**
   ```env
   ALLOWED_ORIGINS=https://your-domain.com,https://app.your-domain.com
   # Not: *
   ```

5. **SSL/TLS**
   - Use latest TLS 1.3
   - Certificate pinning for sensitive clients
   - Automatic certificate renewal (Let's Encrypt)

### Performance

1. **Caching**
   ```python
   # Cache resume scores for 1 day
   # Cache job descriptions for 7 days
   # Cache match results for 30 days
   ```

2. **Database Optimization**
   ```sql
   -- Index frequently queried columns
   CREATE INDEX idx_resumes_owner_id ON resumes(owner_id);
   CREATE INDEX idx_matches_job_id ON resume_job_matches(job_id);
   CREATE INDEX idx_matches_similarity ON resume_job_matches(overall_similarity DESC);
   ```

3. **Load Balancing**
   - Round-robin across API instances
   - Connection draining on updates

### Monitoring & Alerts

```yaml
# Prometheus alerts (alert.rules.yaml)
- alert: HighErrorRate
  expr: rate(http_requests_total{status=~"5.."}[5m]) > 0.05
  annotations:
    summary: "High error rate detected"

- alert: DBConnectionPoolExhausted
  expr: db_connection_pool_utilization > 0.9
  annotations:
    summary: "Database connection pool nearly exhausted"

- alert: CeleryQueueBacklog
  expr: celery_queue_depth > 1000
  annotations:
    summary: "High task queue backlog"
```

---

## Monitoring & Maintenance

### Logging

```bash
# Structured logs to file
docker-compose exec api tail -f /var/log/app.log

# Ship to ELK stack or CloudWatch
filebeat-config.yml:
  output.elasticsearch:
    hosts: ["elasticsearch:9200"]
```

### Metrics & Dashboards

**Prometheus + Grafana:**
```bash
# Access metrics
curl http://localhost:9090/metrics

# Grafana dashboard
open http://localhost:3000
# Import dashboard ID 6417 (FastAPI + Prometheus)
```

### Database Backups

```bash
# Daily backup
0 2 * * * pg_dump -U resume_user resume_intelligence | \
  gzip > /backups/db-$(date +\%Y\%m\%d).sql.gz

# Monthly archive
find /backups -name "*.sql.gz" -mtime +30 -exec rm {} \;

# Test restore (weekly)
pg_restore -U resume_user -d test_db /backups/latest.sql.gz
```

### Dependency Updates

```bash
# Check for vulnerabilities
pip audit

# Update dependencies
pip install --upgrade -r requirements.txt

# Rebuild Docker image
docker build -t resume-intelligence:latest .

# Redeploy
docker-compose up -d api
```

---

## Troubleshooting

### Issue: API won't start

```bash
# Check logs
docker-compose logs api

# Common issues:
# 1. Port already in use
# 2. Database connection failed
# 3. Missing environment variable

# Solution: Check .env file and service dependencies
docker-compose ps
```

### Issue: Database connection timeout

```bash
# Verify PostgreSQL is running
docker-compose exec postgres pg_isready

# Check network connectivity
docker exec api psql -h postgres -U resume_user -d resume_intelligence -c "SELECT 1"

# Increase pool size if needed
DATABASE_POOL_SIZE=30
```

### Issue: Celery tasks not running

```bash
# Check worker logs
docker-compose logs celery-worker-1

# Verify Redis is accessible
redis-cli ping

# Check task queue
redis-cli -n 1 KEYS "*"

# Restart worker
docker-compose restart celery-worker-1
```

### Issue: Out of memory

```bash
# Check memory usage
docker stats

# Solution:
# 1. Reduce worker concurrency
# 2. Increase container memory limits
# 3. Scale to more instances
```

### Issue: Slow API responses

```bash
# Check database slow queries
docker-compose exec postgres psql -U resume_user -d resume_intelligence
> SELECT * FROM pg_stat_statements ORDER BY mean_exec_time DESC;

# Add indexes if needed
# Check Redis connection pool
redis-cli INFO stats

# Profile with tools
pip install py-spy
py-spy record -o profile.svg -- python app/main.py
```

---

## Appendix: Useful Commands

```bash
# View all running containers
docker-compose ps

# Execute command in container
docker-compose exec api python -c "import app; print(app.__version__)"

# Access database shell
docker-compose exec postgres psql -U resume_user -d resume_intelligence

# View database tables
docker-compose exec postgres psql -U resume_user -d resume_intelligence -c "\dt"

# Clear all data (⚠️ destructive)
docker-compose down -v

# View Docker image size
docker images | grep resume-intelligence

# Push to registry
docker tag resume-intelligence:latest your-registry/resume-intelligence:v1.0
docker push your-registry/resume-intelligence:v1.0

# Prune unused Docker resources
docker system prune -a

# Check service health
curl http://localhost:8000/health/ready | jq .
```

---

## Support & Further Reading

- **FastAPI Documentation:** https://fastapi.tiangolo.com/
- **PostgreSQL Documentation:** https://www.postgresql.org/docs/
- **Docker Documentation:** https://docs.docker.com/
- **Celery Documentation:** https://docs.celeryproject.io/
- **Kubernetes Documentation:** https://kubernetes.io/docs/

---

**Deployment Guide Complete**
**Status:** ✅ READY FOR PRODUCTION
**Last Updated:** 2024
