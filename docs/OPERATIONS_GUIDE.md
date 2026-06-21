# Operations Guide
## Resume Intelligence Platform — v1.0

---

## 1. Service Overview

| Service | Port | Purpose | Health URL |
|---------|------|---------|-----------|
| FastAPI API | 8000 | REST API gateway | /health |
| Celery Worker | N/A | Async NLP processing | Flower UI |
| Celery Beat | N/A | Scheduled tasks | Flower UI |
| Flower | 5555 | Celery monitor | / |
| PostgreSQL | 5432 | Primary database | pg_isready |
| Redis | 6379 | Cache and broker | redis-cli ping |
| Elasticsearch | 9200 | Full-text search | /_cluster/health |
| ChromaDB | 8001 | Vector store | /api/v1/heartbeat |
| Prometheus | 9090 | Metrics collection | /-/healthy |
| Grafana | 3001 | Dashboards | /api/health |

---

## 2. Monitoring

### Grafana Dashboards

**Dashboard 1: API Performance**
- Request rate by endpoint (req/s)
- p50/p95/p99 response times
- Error rate (4xx / 5xx)
- Active connections

**Dashboard 2: Celery Workers**
- Tasks received / completed / failed
- Task processing time (p50, p99)
- Queue depth (pending tasks)
- Worker count

**Dashboard 3: Database Health**
- PostgreSQL connections (active / max)
- Query execution time
- Table sizes and row counts
- Cache hit ratio

**Dashboard 4: AI/ML Pipeline**
- Resume parse success/failure rate
- Average NLP processing time
- Embedding generation time
- Match computation time

### Key Metrics to Watch

| Metric | Warning | Critical | Action |
|--------|---------|----------|--------|
| API p99 latency | >500ms | >2s | Scale API pods / check DB |
| Error rate | >1% | >5% | Check logs / Sentry |
| Celery queue depth | >50 | >200 | Scale workers |
| Worker parse failures | >5% | >15% | Check OCR / models |
| DB connections | >80% pool | >95% pool | Add connection pooler |
| Redis memory | >70% | >90% | Flush expired keys / scale |
| Disk usage | >70% | >85% | Clean uploads / expand |

### Alert Response Runbook

#### Alert: HighAPIErrorRate (5xx > 5%)
1. Check `docker compose logs api` for exception traces
2. Check Sentry for error groupings
3. Verify DB connectivity: `docker compose exec postgres pg_isready`
4. Verify Redis: `docker compose exec redis redis-cli ping`
5. Restart API if needed: `docker compose restart api`
6. Escalate to on-call if unresolved in 10 minutes

#### Alert: CeleryWorkerDown
1. Check worker logs: `docker compose logs celery_worker`
2. Check Redis broker: `docker compose exec redis redis-cli ping`
3. Restart worker: `docker compose restart celery_worker`
4. Check for OOM: `docker stats resume_celery_worker`
5. If OOM, reduce `--concurrency` or increase memory limit

#### Alert: ElasticsearchUnhealthy
1. Check ES health: `curl http://localhost:9200/_cluster/health`
2. Check disk space: `df -h`
3. Check ES logs: `docker compose logs elasticsearch`
4. If yellow status (replica missing), ignore for single-node deployment
5. If red status, check indices: `curl http://localhost:9200/_cat/indices`

---

## 3. Logging

### Log Locations
```bash
# Application logs (JSON format in production)
docker compose logs api              # API server
docker compose logs celery_worker    # NLP worker
docker compose logs celery_beat      # Scheduler

# Follow logs in real-time
docker compose logs -f api celery_worker

# Filter for errors only
docker compose logs api 2>&1 | grep '"level":"error"'
```

### Log Structure (JSON)
```json
{
  "timestamp": "2025-01-15T10:30:00.123Z",
  "level": "info",
  "logger": "app.api.v1.endpoints.resumes",
  "event": "Resume uploaded",
  "app": "Resume Intelligence Platform",
  "env": "production",
  "version": "1.0.0",
  "correlation_id": "a3f8b2c1-...",
  "user_id": "user-uuid",
  "resume_id": "resume-uuid",
  "filename": "cv.pdf",
  "file_size": 204800
}
```

### Log Retention
- Development: stdout only (no persistence)
- Production: 30 days in log aggregator (ELK / CloudWatch / Datadog)
- Audit logs: 12 months in PostgreSQL `audit_logs` table

---

## 4. Backup Strategy

### PostgreSQL Backups

```bash
# Manual backup
docker compose exec postgres \
  pg_dump -U resume_user resume_intelligence \
  | gzip > backup_$(date +%Y%m%d_%H%M%S).sql.gz

# Restore from backup
gunzip -c backup_20250115_103000.sql.gz \
  | docker compose exec -T postgres \
  psql -U resume_user resume_intelligence
```

**Automated backup schedule (add to crontab):**
```cron
# Daily backups at 2 AM
0 2 * * * /opt/scripts/backup_postgres.sh

# Weekly full backup at Sunday 1 AM
0 1 * * 0 /opt/scripts/backup_postgres_full.sh
```

**Retention policy:**
- Daily backups: 7 days
- Weekly backups: 4 weeks
- Monthly backups: 6 months

### Elasticsearch Snapshots

```bash
# Register snapshot repository
curl -X PUT "http://localhost:9200/_snapshot/backup_repo" \
  -H "Content-Type: application/json" \
  -d '{"type": "fs", "settings": {"location": "/backups/elasticsearch"}}'

# Create snapshot
curl -X PUT "http://localhost:9200/_snapshot/backup_repo/snapshot_$(date +%Y%m%d)"

# Restore snapshot
curl -X POST "http://localhost:9200/_snapshot/backup_repo/snapshot_20250115/_restore"
```

### ChromaDB Backups

```bash
# Stop ChromaDB, copy data directory
docker compose stop chromadb
docker cp resume_chromadb:/chroma/chroma ./chroma_backup_$(date +%Y%m%d)
docker compose start chromadb
```

---

## 5. Recovery Procedures

### Full Service Recovery

```bash
# Step 1: Stop all services
docker compose down

# Step 2: Restore PostgreSQL
gunzip -c latest_backup.sql.gz | docker compose exec -T postgres psql -U resume_user

# Step 3: Start infrastructure
docker compose up -d postgres redis elasticsearch chromadb

# Step 4: Wait for health
sleep 30
curl http://localhost:9200/_cluster/health

# Step 5: Start application
docker compose up -d api celery_worker celery_beat

# Step 6: Verify
curl http://localhost:8000/health/ready
```

### Database Migration (Zero Downtime)

```bash
# 1. Apply Alembic migration
docker compose exec api alembic upgrade head

# 2. Verify migration
docker compose exec api alembic current

# 3. Rollback if needed
docker compose exec api alembic downgrade -1
```

### Celery Task Purge (Emergency)

```bash
# Purge all pending tasks (use with caution)
docker compose exec redis redis-cli -n 1 FLUSHDB

# Or purge specific queue
docker compose exec celery_worker celery -A app.worker purge
```

---

## 6. Maintenance Procedures

### Deploying a New Version

```bash
# 1. Pull latest code
git pull origin main

# 2. Build new image
docker compose build --no-cache api celery_worker

# 3. Rolling restart (zero downtime with load balancer)
docker compose up -d --no-deps api
docker compose up -d --no-deps celery_worker

# 4. Run migrations
docker compose exec api alembic upgrade head

# 5. Verify health
curl http://localhost:8000/health/ready

# 6. Monitor for 5 minutes
docker compose logs -f api
```

### Updating ML Models

```bash
# 1. Download new spaCy model
docker compose exec api python -m spacy download en_core_web_lg

# 2. Update SENTENCE_TRANSFORMER_MODEL in .env
# (Model is downloaded automatically on first use)

# 3. Restart workers to reload models
docker compose restart celery_worker
```

### Database Cleanup

```bash
# Remove orphaned resumes (no file on disk)
docker compose exec api python scripts/cleanup_orphaned_resumes.py

# Archive old audit logs (> 90 days)
docker compose exec postgres psql -U resume_user -c \
  "DELETE FROM audit_logs WHERE created_at < NOW() - INTERVAL '90 days';"

# Purge expired Redis keys
docker compose exec redis redis-cli SCAN 0 COUNT 1000 | xargs redis-cli DEL
```

---

## 7. Scaling Procedures

### Scale Celery Workers

```bash
# Add more workers (each uses ~2GB RAM for NLP models)
docker compose up -d --scale celery_worker=4

# Monitor worker distribution
open http://localhost:5555  # Flower dashboard
```

### Scale API Servers

```bash
# Scale API (stateless, can scale freely)
docker compose up -d --scale api=3

# Note: Add Nginx load balancer for multiple API instances
```

### Elasticsearch Index Management

```bash
# Check index size
curl "http://localhost:9200/_cat/indices?v&s=store.size:desc"

# Optimize index (merge segments, free deleted docs)
curl -X POST "http://localhost:9200/resumes/_forcemerge?max_num_segments=1"
```

---

## 8. Common Issues & Solutions

| Issue | Symptoms | Solution |
|-------|----------|----------|
| Resume stuck in "processing" | parse_status never changes to "done" | Check celery_worker logs; restart worker |
| ChromaDB connection failed | Embedding service errors | Check ChromaDB container; restart service |
| OCR poor quality | Extracted text garbled | Ensure Tesseract installed; increase DPI in config |
| High memory usage | Workers OOM | Reduce `--concurrency`; restart periodically |
| Slow match computation | >10s for match | Check embedding service; reduce batch size |
| ES "yellow" status | Search degraded | Normal for single-node; add replica node for green |
| JWT expired errors | 401 on valid sessions | Frontend should use refresh token flow |
| Database connection pool exhausted | 503 errors | Add pgBouncer; increase pool_size |
