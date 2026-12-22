# Local Windows demo. Run once online from source, or use the Windows offline bundle.
$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    if (-not (Test-Path '.venv/Scripts/python.exe')) {
        python -m venv .venv
        if ($LASTEXITCODE) { throw 'Python environment setup failed' }
    }
    $python = (Resolve-Path '.venv/Scripts/python.exe').Path
    if (Test-Path wheels) {
        & $python -m pip install --no-index --find-links wheels -r backend/requirements.txt
    } else {
        & $python -m pip install -r backend/requirements.txt
    }
    if ($LASTEXITCODE) { throw 'Dependency install failed' }
    if (-not (Test-Path frontend/dist/index.html)) {
        Push-Location frontend
        try {
            pnpm.cmd install --frozen-lockfile
            if ($LASTEXITCODE) { throw 'Frontend install failed' }
            pnpm.cmd run build
            if ($LASTEXITCODE) { throw 'Frontend build failed' }
        } finally { Pop-Location }
    }
    Set-Location backend
    & $python -m app.preflight
    if ($LASTEXITCODE) { throw 'Release checks failed' }
    Write-Host 'Open http://127.0.0.1:8000/ and press Ctrl+C here to stop.'
    & $python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1
} finally { Pop-Location }
