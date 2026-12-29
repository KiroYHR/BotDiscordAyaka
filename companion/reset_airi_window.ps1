param(
    [switch]$ForceRestart,
    [switch]$FullBody,
    [int]$X = 1460,
    [int]$Y = 490,
    [int]$Width = 440,
    [int]$Height = 540
)

$ErrorActionPreference = "Stop"

if ($FullBody) {
    $X = 1350
    $Y = 310
    $Width = 531
    $Height = 721
}

$ConfigPath = Join-Path $env:APPDATA "ai.moeru.airi\app-config.json"
if (-not (Test-Path $ConfigPath)) {
    Write-Error "Khong tim thay file cau hinh AIRI tai: $ConfigPath"
    exit 1
}

$AiriProcs = Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.ProcessName -match "airi" }
$AiriExe = $null
if ($AiriProcs) {
    try { $AiriExe = ($AiriProcs | Select-Object -First 1).Path } catch {}
    if (-not $ForceRestart) {
        $Ans = Read-Host "AIRI dang chay. Dong AIRI de dat lai vi tri cua so ($X, $Y) va mo lai? (Y/N)"
        if ($Ans -notmatch "^[Yy]") {
            Write-Host "Da huy. Ban co the dong AIRI truoc roi chay lai script nay." -ForegroundColor Yellow
            exit 0
        }
    }
    Write-Host "Dang dong AIRI..." -ForegroundColor Cyan
    $AiriProcs | Stop-Process -Force
    Start-Sleep -Milliseconds 1200
}

# Doc, cap nhat toa do cua so main ve gon trong man hinh 1920x1080
$Json = Get-Content -Path $ConfigPath -Raw -Encoding UTF8 | ConvertFrom-Json
$MainWin = $Json.windows | Where-Object { $_.tag -eq "main" -or $_.title -eq "AIRI" } | Select-Object -First 1
if (-not $MainWin) {
    Write-Error "Khong tim thay muc cua so 'main' trong $ConfigPath"
    exit 1
}

Write-Host "Vi tri cu : x=$($MainWin.x), y=$($MainWin.y), w=$($MainWin.width), h=$($MainWin.height)" -ForegroundColor Yellow
$MainWin.x = $X
$MainWin.y = $Y
$MainWin.width = $Width
$MainWin.height = $Height

$OutJson = $Json | ConvertTo-Json -Depth 10 -Compress
[System.IO.File]::WriteAllText($ConfigPath, $OutJson, [System.Text.UTF8Encoding]::new($false))
Write-Host "Vi tri moi: x=$X, y=$Y, w=$Width, h=$Height" -ForegroundColor Green

if ($AiriExe -and (Test-Path $AiriExe)) {
    Write-Host "Dang mo lai AIRI tu: $AiriExe" -ForegroundColor Cyan
    Start-Process -FilePath $AiriExe
} else {
    Write-Host "Da luu! Hay mo lai AIRI Desktop de thay cua so ve dung cho." -ForegroundColor Green
}
