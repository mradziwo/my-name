param(
    [string]$RepoName = "scholar-dashboard",
    [switch]$Private,
    [switch]$PersistToken   # also store token as a user-level env var
)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if (-not $env:GITHUB_TOKEN) {
    $sec = Read-Host "GitHub access token (needs 'repo' scope)" -AsSecureString
    $env:GITHUB_TOKEN = [Runtime.InteropServices.Marshal]::PtrToStringAuto(
        [Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec))
}
if ($PersistToken) { [Environment]::SetEnvironmentVariable("GITHUB_TOKEN", $env:GITHUB_TOKEN, "User") }

$h = @{ Authorization = "Bearer $env:GITHUB_TOKEN"; "User-Agent" = "scholar-dashboard"; Accept = "application/vnd.github+json" }
$user = (Invoke-RestMethod https://api.github.com/user -Headers $h).login
Write-Host "Authenticated as $user"

try {
    $repo = Invoke-RestMethod "https://api.github.com/repos/$user/$RepoName" -Headers $h
    Write-Host "Repo exists, reusing it"
} catch {
    $body = @{ name = $RepoName; private = [bool]$Private; description = "Citation dashboard" } | ConvertTo-Json
    $repo = Invoke-RestMethod https://api.github.com/user/repos -Method Post -Headers $h -Body $body -ContentType "application/json"
    Write-Host "Created $($repo.html_url)"
}

if (-not (Test-Path .git)) { git init -b main | Out-Null }
git add -A
git diff --cached --quiet; if ($LASTEXITCODE -ne 0) { git commit -m "Scholar citations dashboard" | Out-Null }
if (-not (git remote)) { git remote add origin $repo.clone_url } else { git remote set-url origin $repo.clone_url }

# token passed per-command only; never written to .git/config
$auth = "AUTHORIZATION: basic " + [Convert]::ToBase64String([Text.Encoding]::ASCII.GetBytes("x-access-token:$env:GITHUB_TOKEN"))
git -c "http.extraheader=$auth" push -u origin main
if ($LASTEXITCODE -ne 0) { throw "git push failed" }

if (-not $Private) {
    try {
        Invoke-RestMethod "https://api.github.com/repos/$user/$RepoName/pages" -Method Post -Headers $h `
            -Body (@{ source = @{ branch = "main"; path = "/" } } | ConvertTo-Json) -ContentType "application/json" | Out-Null
    } catch { Write-Host "Pages: $($_.Exception.Message) (may already be enabled)" }
    Write-Host "Site (after first build): https://$user.github.io/$RepoName/"
}
Write-Host "Repo: $($repo.html_url)"
Write-Host "Next: Actions tab -> daily-scholar -> Run workflow to test."
