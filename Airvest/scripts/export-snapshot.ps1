param([string]$Container = "airport-postgres")
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
New-Item -ItemType Directory -Force "$root/snapshot" | Out-Null
docker exec $Container pg_dump -U airport_user -d airport_db -Fc --no-owner --no-acl -f /tmp/airvest.dump
if ($LASTEXITCODE -ne 0) { throw "pg_dump failed" }
docker cp "${Container}:/tmp/airvest.dump" "$root/snapshot/airvest.dump"
if ($LASTEXITCODE -ne 0) { throw "docker cp failed" }
docker exec $Container rm /tmp/airvest.dump
Get-FileHash "$root/snapshot/airvest.dump" -Algorithm SHA256
