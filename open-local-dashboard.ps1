$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

$containerName = 'voiceguard-yubi-local-dashboard'
$imageName = 'voiceguard-yubi:local-dashboard'
$appUrl = 'http://127.0.0.1:8001'

docker info *> $null
if ($LASTEXITCODE -ne 0) {
    throw 'Start Docker Desktop, then click Open-VoiceGuard-Dashboard.bat again.'
}

$existing = docker ps -a --filter "name=^/$containerName$" --format '{{.Names}}'
if ($LASTEXITCODE -ne 0) {
    throw 'Could not check Docker containers.'
}

if ($existing -contains $containerName) {
    $running = docker inspect --format '{{.State.Running}}' $containerName
    if ($LASTEXITCODE -ne 0) {
        throw 'Could not inspect the local dashboard container.'
    }
    if ($running -ne 'true') {
        docker start $containerName | Out-Null
        if ($LASTEXITCODE -ne 0) {
            throw 'Could not start the existing local dashboard container.'
        }
    }
} else {
    docker build --build-arg VITE_LOCAL_DEMO_MODE=true -t $imageName .
    if ($LASTEXITCODE -ne 0) {
        throw 'Docker image build failed. See the Docker output above.'
    }

    docker run -d `
        --name $containerName `
        --publish 127.0.0.1:8001:8000 `
        --mount 'type=volume,source=voiceguard-yubi-local-dashboard-data,target=/app/src/backend/data' `
        --env VASP_LOCAL_DEMO_MODE=true `
        $imageName
    if ($LASTEXITCODE -ne 0) {
        throw 'Could not start the local dashboard container. See the Docker output above.'
    }
}

$ready = $false
for ($attempt = 0; $attempt -lt 45; $attempt++) {
    try {
        $health = Invoke-RestMethod -Uri "$appUrl/health" -TimeoutSec 3
        if ($health.status -eq 'healthy') {
            $ready = $true
            break
        }
    } catch {
        $healthError = $_.Exception.Message
    }
    Start-Sleep -Seconds 2
}

if (-not $ready) {
    throw "The dashboard did not become healthy. Check 'docker logs $containerName'. $healthError"
}

Start-Process $appUrl
Write-Host "VoiceGuard local dashboard opened at $appUrl"
