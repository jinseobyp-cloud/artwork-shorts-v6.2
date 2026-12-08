# artwork-shorts V6.2 Windows One-Click Installer
$ErrorActionPreference = "Stop"
$ScriptRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$SrcSkill = Join-Path $ScriptRoot "artwork-shorts"
$DstSkill = Join-Path $env:USERPROFILE ".agents\skills\artwork-shorts"

Write-Host "=== artwork-shorts V6.2 설치 시작 ===" -ForegroundColor Cyan

# 1. Copy skill directory
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $DstSkill) | Out-Null
if (Test-Path $DstSkill) {
    Write-Host "[1/3] 기존 스킬 폴더 업데이트 중: $DstSkill" -ForegroundColor Yellow
} else {
    Write-Host "[1/3] 스킬 폴더 복사 중: $DstSkill" -ForegroundColor Green
}
Copy-Item -Path $SrcSkill -Destination (Split-Path -Parent $DstSkill) -Recurse -Force

# 2. Install Python packages
Write-Host "[2/3] Python 필수 패키지 설치 중 (Pillow, fonttools)..." -ForegroundColor Green
python -m pip install --upgrade -r (Join-Path $DstSkill "requirements.txt")

# 3. Verify ffmpeg / ffprobe
Write-Host "[3/3] FFmpeg / ffprobe 설치 확인 중..." -ForegroundColor Green
$ff = Get-Command ffmpeg -ErrorAction SilentlyContinue
$fp = Get-Command ffprobe -ErrorAction SilentlyContinue
if (-not $ff -or -not $fp) {
    Write-Host "경고: ffmpeg 또는 ffprobe가 PATH에 없습니다. 아래 명령으로 설치 후 터미널을 재시작하세요:" -ForegroundColor Red
    Write-Host "  winget install Gyan.FFmpeg" -ForegroundColor White
} else {
    Write-Host "확인 완료: $($ff.Source)" -ForegroundColor Cyan
}

Write-Host "`n설치가 완료되었습니다! 스킬 경로: $DstSkill" -ForegroundColor Green
