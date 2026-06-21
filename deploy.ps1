#!/usr/bin/env powershell
# Resume Intelligence Platform - Automated Build & Deployment Script
# Run this script to build and deploy the entire system

param(
    [ValidateSet('build', 'up', 'down', 'logs', 'clean', 'test', 'full')]
    [string]$Action = 'full'
)

$ProjectRoot = "C:\Users\27728\Documents\resume-intelligence-platform"
$ImageName = "resume-intelligence:latest"

function Write-Header {
    param([string]$Text)
    Write-Host "`n" -ForegroundColor White
    Write-Host "╔═══════════════════════════════════════════════════════════╗" -ForegroundColor Cyan
    Write-Host "║ $($Text.PadRight(57)) ║" -ForegroundColor Cyan
    Write-Host "╚═══════════════════════════════════════════════════════════╝" -ForegroundColor Cyan
    Write-Host ""
}

function Write-Success {
    param([string]$Text)
    Write-Host "✅ $Text" -ForegroundColor Green
}

function Write-Error-Custom {
    param([string]$Text)
    Write-Host "❌ $Text" -ForegroundColor Red
}

function Write-Info {
    param([string]$Text)
    Write-Host "ℹ️  $Text" -ForegroundColor Blue
}

function Write-Step {
    param([string]$Text)
    Write-Host "▶️  $Text" -ForegroundColor Yellow
}

# Check Prerequisites
function Check-Prerequisites {
    Write-Header "Checking Prerequisites"
    
    Write-Step "Checking Docker..."
    try {
        $dockerVersion = docker --version
        Write-Success "Docker found: $dockerVersion"
    }
    catch {
        Write-Error-Custom "Docker not found. Please install Docker Desktop."
        exit 1
    }
    
    Write-Step "Checking docker-compose..."
    try {
        $composeVersion = docker-compose --version
        Write-Success "docker-compose found: $composeVersion"
    }
    catch {
        Write-Error-Custom "docker-compose not found."
        exit 1
    }
    
    Write-Step "Checking project directory..."
    if (Test-Path $ProjectRoot) {
        Write-Success "Project directory found: $ProjectRoot"
    }
    else {
        Write-Error-Custom "Project directory not found: $ProjectRoot"
        exit 1
    }
}

# Build Docker Image
function Build-Image {
    Write-Header "Building Docker Image"
    
    Write-Step "Building image: $ImageName"
    Write-Info "This may take 5-10 minutes on first build..."
    
    Push-Location $ProjectRoot
    
    try {
        docker build -t $ImageName . 2>&1
        if ($LASTEXITCODE -eq 0) {
            Write-Success "Image built successfully: $ImageName"
        }
        else {
            Write-Error-Custom "Build failed"
            exit 1
        }
    }
    finally {
        Pop-Location
    }
}

# Verify Image
function Verify-Image {
    Write-Header "Verifying Docker Image"
    
    Write-Step "Checking image..."
    $images = docker images | Select-String "resume-intelligence"
    
    if ($images) {
        Write-Success "Image verified:"
        docker images | Select-String "resume-intelligence" | ForEach-Object { Write-Host "  $_" }
    }
    else {
        Write-Error-Custom "Image not found"
        exit 1
    }
}

# Start Services
function Start-Services {
    Write-Header "Starting Services"
    
    Push-Location $ProjectRoot
    
    try {
        Write-Step "Starting containers with docker-compose..."
        docker-compose up -d 2>&1
        
        if ($LASTEXITCODE -eq 0) {
            Write-Success "Containers started successfully"
        }
        else {
            Write-Error-Custom "Failed to start containers"
            exit 1
        }
    }
    finally {
        Pop-Location
    }
    
    Write-Step "Waiting 30 seconds for services to initialize..."
    Start-Sleep -Seconds 30
    
    Write-Step "Verifying all containers are running..."
    Push-Location $ProjectRoot
    docker-compose ps
    Pop-Location
}

# Check Health
function Check-Health {
    Write-Header "Checking System Health"
    
    Write-Step "API Health Check..."
    $maxRetries = 10
    $retryCount = 0
    
    while ($retryCount -lt $maxRetries) {
        try {
            $response = Invoke-WebRequest -Uri "http://localhost:8000/health" -Method Get -ErrorAction Stop
            if ($response.StatusCode -eq 200) {
                Write-Success "API is healthy"
                break
            }
        }
        catch {
            $retryCount++
            if ($retryCount -lt $maxRetries) {
                Write-Info "Waiting for API... ($retryCount/$maxRetries)"
                Start-Sleep -Seconds 3
            }
            else {
                Write-Error-Custom "API health check failed after $maxRetries attempts"
                exit 1
            }
        }
    }
    
    Write-Step "Readiness Check..."
    try {
        $response = Invoke-WebRequest -Uri "http://localhost:8000/health/ready" -Method Get -ErrorAction Stop
        $content = $response.Content | ConvertFrom-Json
        Write-Success "System is ready: $($content.status)"
        Write-Host "  Checks:" -ForegroundColor Cyan
        $content.checks | ForEach-Object { 
            $_.PSObject.Properties | ForEach-Object {
                Write-Host "    $($_.Name): $($_.Value)" -ForegroundColor Green
            }
        }
    }
    catch {
        Write-Error-Custom "Readiness check failed"
        exit 1
    }
}

# Run Migrations
function Run-Migrations {
    Write-Header "Running Database Migrations"
    
    Push-Location $ProjectRoot
    
    try {
        Write-Step "Applying Alembic migrations..."
        docker-compose exec -T api alembic upgrade head 2>&1
        
        if ($LASTEXITCODE -eq 0) {
            Write-Success "Migrations applied successfully"
        }
        else {
            Write-Error-Custom "Migration failed"
            exit 1
        }
    }
    finally {
        Pop-Location
    }
}

# Display Access Information
function Show-Access-Info {
    Write-Header "System Ready - Access Information"
    
    Write-Host "API Server running at:" -ForegroundColor Cyan
    Write-Host "  Web: http://localhost:8000" -ForegroundColor Yellow
    Write-Host "  Swagger Docs: http://localhost:8000/docs" -ForegroundColor Yellow
    Write-Host "  ReDoc: http://localhost:8000/redoc" -ForegroundColor Yellow
    Write-Host ""
    
    Write-Host "Services:" -ForegroundColor Cyan
    Write-Host "  API: http://localhost:8000" -ForegroundColor Yellow
    Write-Host "  PostgreSQL: localhost:5432" -ForegroundColor Yellow
    Write-Host "  Redis: localhost:6379" -ForegroundColor Yellow
    Write-Host "  Elasticsearch: http://localhost:9200" -ForegroundColor Yellow
    Write-Host "  ChromaDB: http://localhost:8001" -ForegroundColor Yellow
    Write-Host ""
    
    Write-Host "Test the API:" -ForegroundColor Cyan
    Write-Host "  " 'curl http://localhost:8000/health' -ForegroundColor Yellow
    Write-Host ""
    
    Write-Host "View logs:" -ForegroundColor Cyan
    Write-Host "  " 'docker-compose logs -f api' -ForegroundColor Yellow
    Write-Host ""
}

# View Logs
function View-Logs {
    Write-Header "Application Logs"
    
    Push-Location $ProjectRoot
    docker-compose logs -f api
    Pop-Location
}

# Stop Services
function Stop-Services {
    Write-Header "Stopping Services"
    
    Push-Location $ProjectRoot
    
    try {
        Write-Step "Stopping containers..."
        docker-compose stop 2>&1
        Write-Success "Containers stopped"
    }
    finally {
        Pop-Location
    }
}

# Clean Up
function Clean-Up {
    Write-Header "Cleaning Up"
    
    Push-Location $ProjectRoot
    
    try {
        Write-Step "Removing containers and volumes..."
        docker-compose down -v 2>&1
        
        Write-Step "Pruning unused Docker resources..."
        docker system prune -f 2>&1
        
        Write-Success "Cleanup complete"
    }
    finally {
        Pop-Location
    }
}

# Run Tests
function Run-Tests {
    Write-Header "Running System Tests"
    
    Write-Step "Creating test user..."
    $userData = @{
        email = "test@example.com"
        password = "TestPassword123!"
    } | ConvertTo-Json
    
    try {
        $userResponse = Invoke-WebRequest -Uri "http://localhost:8000/api/v1/auth/register" `
            -Method Post `
            -Headers @{"Content-Type" = "application/json"} `
            -Body $userData `
            -ErrorAction Stop
        
        if ($userResponse.StatusCode -eq 200) {
            Write-Success "Test user created"
        }
    }
    catch {
        Write-Error-Custom "Failed to create test user: $_"
    }
    
    Write-Step "Testing API health endpoints..."
    try {
        $health = Invoke-WebRequest -Uri "http://localhost:8000/health" -Method Get -ErrorAction Stop
        Write-Success "Health check passed"
    }
    catch {
        Write-Error-Custom "Health check failed"
    }
    
    Write-Step "Testing API documentation..."
    try {
        $docs = Invoke-WebRequest -Uri "http://localhost:8000/docs" -Method Get -ErrorAction Stop
        Write-Success "API documentation accessible"
    }
    catch {
        Write-Error-Custom "API documentation not accessible"
    }
}

# Main Execution
function Main {
    Write-Host ""
    Write-Host "╔════════════════════════════════════════════════════════════╗"
    Write-Host "║  Resume Intelligence Platform - Build & Deploy Script     ║"
    Write-Host "╚════════════════════════════════════════════════════════════╝"
    Write-Host ""
    
    Check-Prerequisites
    
    switch ($Action) {
        'build' {
            Build-Image
            Verify-Image
        }
        'up' {
            Check-Prerequisites
            Start-Services
            Check-Health
            Run-Migrations
            Show-Access-Info
        }
        'down' {
            Stop-Services
        }
        'logs' {
            View-Logs
        }
        'clean' {
            Stop-Services
            Clean-Up
        }
        'test' {
            Run-Tests
        }
        'full' {
            Build-Image
            Verify-Image
            Start-Services
            Check-Health
            Run-Migrations
            Show-Access-Info
        }
    }
    
    Write-Host ""
    Write-Success "Operation completed successfully!"
    Write-Host ""
}

# Run main
Main
