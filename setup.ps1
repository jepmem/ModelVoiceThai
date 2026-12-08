$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$env:UV_PYTHON_INSTALL_DIR = Join-Path $PSScriptRoot '.runtime'
$env:UV_CACHE_DIR = Join-Path $PSScriptRoot '.cache/uv'
function Check-Exit { if ($LASTEXITCODE -ne 0) { throw "Command failed: $LASTEXITCODE" } }
if (-not (Test-Path '.bootstrap/bin/uv.exe')) {
    python -m pip install --target .bootstrap uv
    Check-Exit
}
$voiceUv = Join-Path $PSScriptRoot '.bootstrap/bin/uv.exe'
& $voiceUv python install 3.11
Check-Exit
if (-not (Test-Path '.venv/Scripts/python.exe')) { & $voiceUv venv --python 3.11 .venv; Check-Exit }
$repos = @{
    'VoxCPM' = 'https://github.com/OpenBMB/VoxCPM.git'
    'wayu-tts' = 'https://github.com/wayu-research/wayu-tts-inference.git'
    'PyThaiTTS' = 'https://github.com/PyThaiNLP/PyThaiTTS.git'
    'thonburian-tts' = 'https://github.com/biodatlab/thonburian-tts.git'
    'f5-tts-thai' = 'https://github.com/VYNCX/F5-TTS-THAI.git'
    'OpenVoice' = 'https://github.com/myshell-ai/OpenVoice.git'
}
$voiceSources = Get-Content -LiteralPath 'sources.lock.json' -Raw | ConvertFrom-Json
foreach ($repo in $repos.GetEnumerator()) {
    $target = Join-Path 'vendor' $repo.Key
    if (-not (Test-Path $target)) {
        git clone --depth 1 $repo.Value $target
        Check-Exit
        $revision = $voiceSources.($repo.Key)
        git -C $target fetch --depth 1 origin $revision
        Check-Exit
        git -C $target checkout $revision
        Check-Exit
    }
}
& $voiceUv pip install --python .venv/Scripts/python.exe torch==2.8.0 torchaudio==2.8.0 --index-url https://download.pytorch.org/whl/cu128
Check-Exit
& $voiceUv pip install --python .venv/Scripts/python.exe -r requirements-lock.txt --constraint scripts/constraints.txt
Check-Exit
& $voiceUv pip install --python .venv/Scripts/python.exe --no-cache -r requirements-voice-conversion.txt --constraint scripts/constraints.txt
Check-Exit
& .venv/Scripts/python.exe scripts/download_models.py
Check-Exit
& .venv/Scripts/python.exe scripts/prepare_voices.py
Check-Exit
& .venv/Scripts/python.exe scripts/setup_cloning_modes.py
Check-Exit
Write-Host 'Ready. Run start.bat and open http://127.0.0.1:7860' -ForegroundColor Green
