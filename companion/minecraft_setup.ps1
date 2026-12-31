param(
    [string]$TargetDir = "E:\DuAnCaNhan\Minecraft\airi-minecraft",
    [string]$AiriApiKey = "",
    [int]$ServerPort = 25565,
    [string]$McVersion = "26.1"
)

$ErrorActionPreference = "Stop"

Write-Host "=== Thiet lap Ayaka Minecraft Companion (moeru-ai/airi-minecraft) ===" -ForegroundColor Cyan

if (-not (Get-Command pnpm -ErrorAction SilentlyContinue)) {
    Write-Host "Chua co pnpm, dang bat corepack..." -ForegroundColor Yellow
    corepack enable
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Dang cai pnpm qua npm..." -ForegroundColor Yellow
        npm install -g pnpm
    }
}

$ParentDir = Split-Path -Parent $TargetDir
if (-not (Test-Path $ParentDir)) {
    New-Item -ItemType Directory -Path $ParentDir | Out-Null
}

if (-not (Test-Path $TargetDir)) {
    Write-Host "Dang clone moeru-ai/airi-minecraft vao $TargetDir ..." -ForegroundColor Cyan
    git clone https://github.com/moeru-ai/airi-minecraft.git $TargetDir
} else {
    Write-Host "Thu muc $TargetDir da ton tai, bo qua buoc clone." -ForegroundColor Yellow
}

$EnvFile = Join-Path $TargetDir ".env.local"
if (-not (Test-Path $EnvFile)) {
    $KeyValue = if ($AiriApiKey) { $AiriApiKey } else { "your_airi_api_key_here" }
    $EnvContent = @"
OPENAI_API_KEY=$KeyValue
OPENAI_API_BASEURL=https://botdiscordayaka.onrender.com/v1
OPENAI_MODEL=ayaka-companion
OPENAI_REASONING_MODEL=ayaka-companion

BOT_USERNAME=KamisatoAyaka
BOT_HOSTNAME=localhost
BOT_PORT=$ServerPort
BOT_PASSWORD=
BOT_VERSION=$McVersion
BOT_OWNER=Kiro
BOT_PRIVATE_CHAT=true

AIRI_WS_BASEURL=ws://127.0.0.1:6121/ws
AIRI_CLIENT_NAME=ayaka-minecraft
AIRI_WS_TOKEN=
LYRICS_OFFSET_MS=0
LYRICSPLUS_CACHE_DIR=
"@
    Set-Content -Path $EnvFile -Value $EnvContent -Encoding UTF8
    Write-Host "Da tao $EnvFile (hay dien AIRI_API_KEY that neu chua truyen tham so)." -ForegroundColor Green
} else {
    Write-Host "Giu nguyen file $EnvFile da co." -ForegroundColor Yellow
}

Write-Host "Dang cai dat dependencies bang pnpm (nang mineflayer len 4.39.1 ho tro 26.1)..." -ForegroundColor Cyan
Push-Location $TargetDir
try {
    pnpm install
    pnpm add mineflayer@4.39.1 minecraft-data@latest prismarine-block@1.23.0 prismarine-item@1.18.0
} finally {
    Pop-Location
}

Write-Host ""
Write-Host "Hoan tat! Cach khoi chay Ayaka trong Minecraft:" -ForegroundColor Green
Write-Host "  1. Mo server Minecraft (hoac Open to LAN, chinh BOT_PORT trong .env.local)"
Write-Host "  2. Chay: cd '$TargetDir'; pnpm start"
Write-Host "  3. Trong game go: #help, #follow, hoac nhan chat binh thuong cho KamisatoAyaka!"
