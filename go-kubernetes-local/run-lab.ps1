param([ValidateSet('all','deploy','collect','finish')][string]$Mode='all',[string]$ResumeRun='')
$ErrorActionPreference='Stop'
Set-Location -LiteralPath $PSScriptRoot
$toolsDir=Join-Path $PSScriptRoot '.tools'
$resultsDir=Join-Path $PSScriptRoot 'results'
New-Item -ItemType Directory -Force -Path $toolsDir,$resultsDir | Out-Null
$runId=(Get-Date).ToUniversalTime().ToString('yyyyMMddTHHmmssZ')
if($Mode -eq 'finish') {
    if($ResumeRun -notmatch '^\d{8}T\d{6}Z$') { throw 'Specify a valid existing run ID for finish mode.' }
    $runId=$ResumeRun
    if(-not (Test-Path -LiteralPath (Join-Path $resultsDir "$runId\locust.txt"))) { throw 'The requested Locust run was not found.' }
}
$utf8=New-Object System.Text.UTF8Encoding($false)
Start-Transcript -Path (Join-Path $resultsDir "bootstrap-$runId.txt") -Append
function Invoke-Docker {
    & docker @args
    if ($LASTEXITCODE -ne 0) { throw "Docker exited with code $LASTEXITCODE" }
}
try {
    Write-Host 'Local Kubernetes lab. No cloud account or paid services.' -ForegroundColor Cyan
    $infoRaw=& docker info --format '{{json .}}'
    if ($LASTEXITCODE -ne 0) { throw 'Start Docker Desktop with Linux containers, then rerun this file.' }
    $info=$infoRaw | ConvertFrom-Json
    if ($info.OSType -ne 'linux') { throw 'Docker Desktop must use Linux containers.' }
    if ($info.MemTotal -lt 4GB) { Write-Warning 'Docker has less than 4 GB RAM. 6 GB and 4 CPUs are recommended for this lab.' }
    $hostInfo=@{docker_version=$info.ServerVersion;docker_cpus=$info.NCPU;docker_memory_bytes=$info.MemTotal;run_id=$runId;environment='Local Docker Desktop + Kind'}
    $kind=Join-Path $toolsDir 'kind.exe'
    $kindHash=Join-Path $toolsDir 'kind.sha256sum'
    if (-not (Test-Path -LiteralPath $kind) -or -not (Test-Path -LiteralPath $kindHash)) {
        [Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12
        $kindUrl='https://kind.sigs.k8s.io/dl/v0.30.0/kind-windows-amd64'
        Write-Host 'Downloading Kind v0.30.0 and verifying SHA-256...'
        Invoke-WebRequest -UseBasicParsing -Uri $kindUrl -OutFile $kind
        Invoke-WebRequest -UseBasicParsing -Uri ($kindUrl+'.sha256sum') -OutFile $kindHash
    }
    $expected=(Get-Content -LiteralPath $kindHash -Raw).Trim().Split(' ')[0]
    $actual=(Get-FileHash -LiteralPath $kind -Algorithm SHA256).Hash
    if ($actual -ne $expected) { Remove-Item -LiteralPath $kind; throw 'Kind SHA-256 mismatch.' }
    if ($Mode -ne 'collect' -and $Mode -ne 'finish') {
        Invoke-Docker build --target api -t stats-lab-api:1.0 .
        Invoke-Docker build --target lab -t stats-lab-tools:1.0 .
    }
    $hostInfo.api_image_bytes=[long](& docker image inspect stats-lab-api:1.0 --format '{{.Size}}')
    [IO.File]::WriteAllText((Join-Path $resultsDir 'host.json'),($hostInfo | ConvertTo-Json),$utf8)
    $clusterNames=& $kind get clusters
    if ($LASTEXITCODE -ne 0) { throw 'Unable to list Kind clusters.' }
    $hostConfig=Join-Path $toolsDir 'host.kubeconfig'
    if ('stats-lab' -notin @($clusterNames)) {
        foreach ($port in @(18080,13000,19090,19093)) {
            if (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) { throw "Local port $port is already in use." }
        }
        & $kind create cluster --name stats-lab --config k8s/kind.yaml --image 'kindest/node:v1.34.0@sha256:7416a61b42b1662ca6ca89f02028ac133a309a2a30ba309614e8ec94d976dc5a' --kubeconfig $hostConfig --wait 5m
        if ($LASTEXITCODE -ne 0) { throw 'Kind cluster creation failed.' }
    }
    & $kind load docker-image stats-lab-api:1.0 --name stats-lab
    if ($LASTEXITCODE -ne 0) { throw 'Loading the application image into Kind failed.' }
    $internalConfig=& $kind get kubeconfig --name stats-lab --internal
    if ($LASTEXITCODE -ne 0) { throw 'Cannot obtain internal kubeconfig.' }
    [IO.File]::WriteAllText((Join-Path $toolsDir 'container.kubeconfig'),($internalConfig -join "`n")+"`n",$utf8)
    $externalConfig=& $kind get kubeconfig --name stats-lab
    [IO.File]::WriteAllText($hostConfig,($externalConfig -join "`n")+"`n",$utf8)
    Invoke-Docker run --rm --network kind --shm-size=256m --mount "type=bind,source=$PSScriptRoot,target=/project" -e "RUN_ID=$runId" stats-lab-tools:1.0 $Mode
    Write-Host 'Completed. Open the reports folder for the PDFs.' -ForegroundColor Green
    Write-Host 'API: http://localhost:18080/healthz'
    Write-Host 'Grafana: http://localhost:13000'
    Write-Host 'Prometheus: http://localhost:19090'
    Write-Host 'Alertmanager: http://localhost:19093'
    Write-Host 'The local cluster stays running so you can inspect it.'
} finally {
    Stop-Transcript
}
