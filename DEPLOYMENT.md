# Validation Service - Deployment Guide

## Overview

The Validation Service is a Flask-based web application that dynamically executes validation scripts, tracks execution history, and manages output files through both a web interface and REST API.

**Technology Stack:**
- Flask 3.1.3 (Web Framework)
- SQLAlchemy 3.1.1 (ORM & Database)
- SQLite (Default Database)
- Python 3.7+
- Pandas (Data Processing)
- Pillow (Image Processing)

---

## Pre-Deployment Checklist

- [ ] Python 3.7 or higher installed
- [ ] Git repository cloned/downloaded
- [ ] Internet connection for initial dependency installation
- [ ] Port 5000 available (or configurable alternative)
- [ ] Sufficient disk space for outputs folder
- [ ] Read/write permissions to project directory

---

## Installation & Setup

### 1. Environment Preparation

**Windows:**
```bash
# Create virtual environment
python -m venv venv

# Activate virtual environment
venv\Scripts\activate
```

**Linux/macOS:**
```bash
# Create virtual environment
python3 -m venv venv

# Activate virtual environment
source venv/bin/activate
```

### 2. Install Dependencies

```bash
# Upgrade pip
pip install --upgrade pip

# Install required packages
pip install -r requirements.txt
```

**Required packages:**
- Flask==3.1.3
- Flask-SQLAlchemy==3.1.1
- Werkzeug==3.1.8
- Jinja2==3.1.6
- pandas
- Pillow

### 3. Verify Installation

```bash
python -c "import flask; import flask_sqlalchemy; import pandas; import PIL; print('All dependencies installed successfully')"
```

---

## Configuration

### Application Settings

Edit `app.py` to configure:

```python
# Database Configuration
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///validation_runs.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# Folder Configuration
VALIDATION_FOLDER = "validations"  # Where validation scripts are located
OUTPUT_FOLDER = "outputs"          # Where generated files are stored
```

### Environment-Specific Configuration (Recommended)

Create a `.env` file in the project root:

```env
FLASK_ENV=production
FLASK_DEBUG=0
FLASK_PORT=5000
DATABASE_URL=sqlite:///validation_runs.db
```

---

## Deployment Methods

### Method 1: Local/Development Deployment

**Quick start for local testing:**

```bash
python app.py
```

The application will start at `http://localhost:5000`

**Note:** Development server is not suitable for production. Use for testing only.

---

### Method 2: Production Deployment with Gunicorn

**Installation:**
```bash
pip install gunicorn
```

**Start the application:**
```bash
gunicorn -w 4 -b 0.0.0.0:5000 app:app
```

**Options:**
- `-w 4`: Number of worker processes (adjust based on CPU cores)
- `-b 0.0.0.0:5000`: Bind to all interfaces on port 5000
- `--timeout 120`: Request timeout in seconds (for long-running validations)

**With configuration file (gunicorn_config.py):**
```python
import multiprocessing

workers = multiprocessing.cpu_count() * 2 + 1
worker_class = "sync"
bind = "0.0.0.0:5000"
timeout = 120
keepalive = 5
max_requests = 1000
max_requests_jitter = 50
```

Then run:
```bash
gunicorn -c gunicorn_config.py app:app
```

---

### Method 3: Docker Deployment

**Create a Dockerfile:**
```dockerfile
FROM python:3.11-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    gcc \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt gunicorn

# Copy application files
COPY . .

# Create necessary directories
RUN mkdir -p outputs validations

# Expose port
EXPOSE 5000

# Start application
CMD ["gunicorn", "-w", "4", "-b", "0.0.0.0:5000", "app:app"]
```

**Create a .dockerignore:**
```
venv/
__pycache__/
*.pyc
.git
.gitignore
*.db
.DS_Store
instance/
```

**Build and run:**
```bash
# Build image
docker build -t validation-service:1.0 .

# Run container
docker run -p 5000:5000 \
  -v $(pwd)/outputs:/app/outputs \
  -v $(pwd)/validations:/app/validations \
  validation-service:1.0
```

---

### Method 4: Docker Compose Deployment (with Reverse Proxy)

**Create docker-compose.yml:**
```yaml
version: '3.8'

services:
  web:
    build: .
    ports:
      - "5000:5000"
    volumes:
      - ./outputs:/app/outputs
      - ./validations:/app/validations
      - ./validation_runs.db:/app/validation_runs.db
    environment:
      - FLASK_ENV=production
      - FLASK_DEBUG=0
    restart: unless-stopped
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:5000/"]
      interval: 30s
      timeout: 10s
      retries: 3
      start_period: 40s

  nginx:
    image: nginx:alpine
    ports:
      - "80:80"
      - "443:443"
    volumes:
      - ./nginx.conf:/etc/nginx/nginx.conf:ro
      - ./ssl:/etc/nginx/ssl:ro
    depends_on:
      - web
    restart: unless-stopped
```

**Create nginx.conf (basic reverse proxy):**
```nginx
user nginx;
worker_processes auto;
error_log /var/log/nginx/error.log warn;
pid /var/run/nginx.pid;

events {
    worker_connections 1024;
}

http {
    include /etc/nginx/mime.types;
    default_type application/octet-stream;

    log_format main '$remote_addr - $remote_user [$time_local] "$request" '
                    '$status $body_bytes_sent "$http_referer" '
                    '"$http_user_agent" "$http_x_forwarded_for"';

    access_log /var/log/nginx/access.log main;

    sendfile on;
    tcp_nopush on;
    tcp_nodelay on;
    keepalive_timeout 65;
    types_hash_max_size 2048;

    upstream flask_app {
        server web:5000;
    }

    server {
        listen 80;
        server_name _;
        client_max_body_size 100M;

        location / {
            proxy_pass http://flask_app;
            proxy_set_header Host $host;
            proxy_set_header X-Real-IP $remote_addr;
            proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
            proxy_set_header X-Forwarded-Proto $scheme;
            proxy_redirect off;
            
            # Timeouts for long-running validations
            proxy_connect_timeout 120s;
            proxy_send_timeout 120s;
            proxy_read_timeout 120s;
        }
    }
}
```

**Run:**
```bash
docker-compose up -d
```

---

### Method 5: Windows Service Deployment

**Create a batch file (run_service.bat):**
```batch
@echo off
cd /d "%~dp0"
python -m venv venv
call venv\Scripts\activate.bat
pip install -r requirements.txt
python app.py
```

**Install as service using NSSM (Non-Sucking Service Manager):**
```bash
# Download NSSM from https://nssm.cc/download
# Extract and add to PATH

nssm install ValidationService "python app.py"
nssm set ValidationService AppDirectory "C:\path\to\validation-service"
nssm set ValidationService AppExit Default Restart
nssm start ValidationService
```

**Manage service:**
```bash
nssm status ValidationService      # Check status
nssm stop ValidationService        # Stop service
nssm start ValidationService       # Start service
nssm remove ValidationService      # Remove service
```

---

## Database Initialization

The SQLite database is automatically created on first run. To manually initialize:

```python
from app import app, db

with app.app_context():
    db.create_all()
    print("Database initialized successfully")
```

Or via Python shell:
```bash
python
>>> from app import app, db
>>> with app.app_context():
...     db.create_all()
>>> exit()
```

---

## File Structure for Deployment

```
validation-service/
├── app.py                    # Main Flask application
├── requirements.txt          # Python dependencies
├── validations/              # Directory for validation scripts
│   ├── file_size_check.py
│   ├── json_validator.py
│   ├── image_counter.py
│   └── ...
├── templates/                # HTML templates
│   ├── index.html
│   ├── history.html
│   └── api_docs.html
├── outputs/                  # Generated output files
├── instance/                 # Flask instance folder (auto-created)
├── validation_runs.db        # SQLite database (auto-created)
├── API_REFERENCE.md
├── OUTPUT_PATH_GUIDE.md
├── DEPLOYMENT.md
└── Dockerfile               # Optional: for containerization
```

---

## Security Considerations

### 1. Protect Sensitive Data

- **Environment Variables:** Store sensitive config in environment variables
  ```bash
  export DATABASE_URL="postgresql://user:password@host/db"
  export SECRET_KEY="your-secret-key"
  ```

- **Database:** Use strong authentication for production databases
  ```python
  # Use environment variable for production
  import os
  app.config['SQLALCHEMY_DATABASE_URI'] = os.getenv('DATABASE_URL', 'sqlite:///validation_runs.db')
  ```

### 2. Enable HTTPS/SSL

Update nginx configuration to redirect HTTP to HTTPS:
```nginx
server {
    listen 80;
    server_name _;
    return 301 https://$host$request_uri;
}

server {
    listen 443 ssl http2;
    server_name _;
    
    ssl_certificate /etc/nginx/ssl/cert.pem;
    ssl_certificate_key /etc/nginx/ssl/key.pem;
    
    # ... rest of configuration
}
```

### 3. Limit Request Size

Prevent abuse by limiting upload/request sizes:
```python
app.config['MAX_CONTENT_LENGTH'] = 100 * 1024 * 1024  # 100MB max
```

### 4. Validate Input

All validation scripts must be pre-approved and located in the `validations/` folder. Prevent path traversal attacks:
```python
# In app.py, ensure script names are validated
import os
script_name = os.path.basename(script_name)  # Remove any directory components
```

### 5. Rate Limiting

Install Flask-Limiter for rate limiting:
```bash
pip install Flask-Limiter
```

```python
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

limiter = Limiter(
    app=app,
    key_func=get_remote_address,
    default_limits=["200 per day", "50 per hour"]
)

@app.route('/api/validate', methods=['POST'])
@limiter.limit("10 per hour")
def validate():
    # ... route implementation
```

---

## Monitoring & Logging

### 1. Application Logging

Add logging to app.py:
```python
import logging
from logging.handlers import RotatingFileHandler

if not app.debug:
    if not os.path.exists('logs'):
        os.mkdir('logs')
    file_handler = RotatingFileHandler('logs/validation_service.log', 
                                       maxBytes=10240000, backupCount=10)
    file_handler.setFormatter(logging.Formatter(
        '%(asctime)s %(levelname)s: %(message)s [in %(pathname)s:%(lineno)d]'
    ))
    file_handler.setLevel(logging.INFO)
    app.logger.addHandler(file_handler)
    app.logger.setLevel(logging.INFO)
    app.logger.info('Validation Service startup')
```

### 2. Health Check Endpoint

```python
@app.route('/health', methods=['GET'])
def health_check():
    try:
        db.session.execute('SELECT 1')
        return jsonify({'status': 'healthy', 'timestamp': datetime.utcnow()}), 200
    except Exception as e:
        return jsonify({'status': 'unhealthy', 'error': str(e)}), 500
```

### 3. Monitor Disk Space

```python
import shutil

@app.route('/api/system-status', methods=['GET'])
def system_status():
    usage = shutil.disk_usage('.')
    return jsonify({
        'disk_total_gb': usage.total / (1024**3),
        'disk_used_gb': usage.used / (1024**3),
        'disk_free_gb': usage.free / (1024**3),
        'disk_percent': (usage.used / usage.total) * 100
    })
```

---

## Performance Tuning

### 1. Database Connection Pooling

```python
from sqlalchemy.pool import NullPool

# For SQLite (single-threaded):
app.config['SQLALCHEMY_ENGINE_OPTIONS'] = {
    'connect_args': {'check_same_thread': False},
    'poolclass': NullPool,
}

# For PostgreSQL (production):
app.config['SQLALCHEMY_ENGINE_OPTIONS'] = {
    'pool_size': 20,
    'pool_recycle': 3600,
    'pool_pre_ping': True,
}
```

### 2. Caching

Add caching for validation history:
```bash
pip install Flask-Caching
```

```python
from flask_caching import Cache

cache = Cache(app, config={'CACHE_TYPE': 'simple'})

@app.route('/api/validations')
@cache.cached(timeout=300, query_string=True)
def get_validations():
    # ... route implementation
```

### 3. Compression

Enable gzip compression:
```bash
pip install Flask-Compress
```

```python
from flask_compress import Compress
Compress(app)
```

---

## Backup & Recovery

### 1. Database Backup

**Daily backup script (backup.sh):**
```bash
#!/bin/bash
BACKUP_DIR="./backups"
DB_FILE="validation_runs.db"
TIMESTAMP=$(date +"%Y%m%d_%H%M%S")

mkdir -p $BACKUP_DIR
cp $DB_FILE $BACKUP_DIR/validation_runs_$TIMESTAMP.db
gzip $BACKUP_DIR/validation_runs_$TIMESTAMP.db

# Keep only last 30 days
find $BACKUP_DIR -name "*.gz" -mtime +30 -delete

echo "Backup completed: $BACKUP_DIR/validation_runs_$TIMESTAMP.db.gz"
```

**Schedule with cron (Linux/macOS):**
```bash
0 2 * * * /path/to/backup.sh  # Daily at 2 AM
```

**Schedule with Task Scheduler (Windows):**
Create a task to run the backup batch file daily.

### 2. Output Files Backup

```bash
#!/bin/bash
BACKUP_DIR="./backups/outputs"
SOURCE_DIR="./outputs"
TIMESTAMP=$(date +"%Y%m%d_%H%M%S")

mkdir -p $BACKUP_DIR
tar -czf $BACKUP_DIR/outputs_$TIMESTAMP.tar.gz $SOURCE_DIR/
find $BACKUP_DIR -name "*.tar.gz" -mtime +30 -delete
```

---

## Troubleshooting

### Issue: Port Already in Use

```bash
# Windows
netstat -ano | findstr :5000
taskkill /PID <PID> /F

# Linux/macOS
lsof -i :5000
kill -9 <PID>
```

### Issue: Database Locked

SQLite can have concurrency issues. For production, migrate to PostgreSQL:

```bash
pip install psycopg2-binary
```

```python
import os
app.config['SQLALCHEMY_DATABASE_URI'] = os.getenv(
    'DATABASE_URL',
    'postgresql://user:password@localhost/validation_db'
)
```

### Issue: Memory Leak with Long-Running Validations

Implement request timeout and cleanup:
```python
import signal

def timeout_handler(signum, frame):
    raise TimeoutError("Validation execution timeout")

signal.signal(signal.SIGALRM, timeout_handler)
signal.alarm(300)  # 5 minute timeout
```

### Issue: Permission Denied on Output Files

Ensure proper permissions:
```bash
# Linux/macOS
chmod 755 outputs
chmod 755 validations

# Windows (PowerShell)
icacls outputs /grant:r "%username%":F
```

---

## Maintenance Schedule

| Task | Frequency | Command |
|------|-----------|---------|
| Database backup | Daily | `./backup.sh` |
| Log rotation | Weekly | Check logs/ directory |
| Dependency updates | Monthly | `pip list --outdated` |
| Security patches | As needed | `pip install --upgrade` |
| Database cleanup | Monthly | Remove old records |

---

## Production Checklist

Before going live:

- [ ] Use PostgreSQL or MySQL instead of SQLite
- [ ] Enable HTTPS/SSL
- [ ] Set `FLASK_ENV=production` and `FLASK_DEBUG=0`
- [ ] Configure proper logging and monitoring
- [ ] Set up automated backups
- [ ] Configure rate limiting
- [ ] Enable CORS only for trusted domains
- [ ] Set strong database credentials
- [ ] Configure firewall rules
- [ ] Set up health check monitoring
- [ ] Document all custom validation scripts
- [ ] Load test the application
- [ ] Prepare disaster recovery plan

---

## Support & Documentation

For more information:
- [Flask Documentation](https://flask.palletsprojects.com/)
- [SQLAlchemy Documentation](https://www.sqlalchemy.org/)
- [Gunicorn Documentation](https://gunicorn.org/)
- [Docker Documentation](https://docs.docker.com/)

---

## Revision History

| Version | Date | Changes |
|---------|------|---------|
| 1.0 | 2026-06-04 | Initial deployment guide |

