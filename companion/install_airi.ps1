param(
    [switch]$DownloadOnly
)

$ErrorActionPreference = "Stop"

$DownloadsDir = Join-Path $PSScriptRoot "downloads"
if (-not (Test-Path $DownloadsDir)) {
    New-Item -ItemType Directory -Path $DownloadsDir | Out-Null
}

Write-Host "Dang kiem tra phien ban moi nhat cua Project AIRI (moeru-ai/airi)..." -ForegroundColor Cyan
$Headers = @{ "User-Agent" = "KamisatoAyakaCompanionSetup/1.0" }
$Release = Invoke-RestMethod -Uri "https://api.github.com/repos/moeru-ai/airi/releases/latest" -Headers $Headers
$Asset = $Release.assets | Where-Object { $_.name -like "*windows-x64-setup.exe" } | Select-Object -First 1

if (-not $Asset) {
    Write-Error "Khong tim thay file cai dat Windows (*windows-x64-setup.exe) trong ban phat hanh $($Release.tag_name)."
    exit 1
}

$SizeMB = [math]::Round($Asset.size / 1MB, 1)
$OutFile = Join-Path $DownloadsDir $Asset.name
Write-Host "Tim thay: $($Release.tag_name) -> $($Asset.name) ($SizeMB MB)" -ForegroundColor Green

if (Test-Path $OutFile) {
    $ExistingSize = (Get-Item $OutFile).Length
    if ($ExistingSize -eq $Asset.size) {
        Write-Host "File cai dat da co san tai: $OutFile" -ForegroundColor Yellow
    } else {
        Write-Host "File cu khong khop kich thuoc, dang tai lai..." -ForegroundColor Yellow
        Invoke-WebRequest -Uri $Asset.browser_download_url -OutFile $OutFile -Headers $Headers
    }
} else {
    Write-Host "Dang tai ve: $OutFile ..." -ForegroundColor Cyan
    Invoke-WebRequest -Uri $Asset.browser_download_url -OutFile $OutFile -Headers $Headers
    Write-Host "Da tai xong: $OutFile" -ForegroundColor Green
}

if ($DownloadOnly) {
    Write-Host "Che do -DownloadOnly: khong tu dong mo trinh cai dat." -ForegroundColor Yellow
    exit 0
}

$Answer = Read-Host "Ban co muon mo trinh cai dat AIRI Desktop ngay bay gio khong? (Y/N)"
if ($Answer -match "^[Yy]") {
    Write-Host "Dang khoi chay $OutFile ..." -ForegroundColor Cyan
    Start-Process -FilePath $OutFile
} else {
    Write-Host "Ban co the tu mo sau tai: $OutFile" -ForegroundColor Yellow
}
