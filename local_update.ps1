$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
python fetch_scholar.py
git add data
git diff --cached --quiet
if ($LASTEXITCODE -eq 0) { exit 0 }
git commit -m "Daily citation snapshot" | Out-Null
git pull --rebase -X theirs origin main
$tok = $env:GITHUB_TOKEN
if (-not $tok) { $tok = [Environment]::GetEnvironmentVariable("GITHUB_TOKEN", "User") }
$auth = "AUTHORIZATION: basic " + [Convert]::ToBase64String([Text.Encoding]::ASCII.GetBytes("x-access-token:$tok"))
git -c "http.extraheader=$auth" push origin main
