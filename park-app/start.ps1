$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot

try {
    $pythonCommand = Get-Command python -ErrorAction SilentlyContinue
    if (-not $pythonCommand) {
        throw 'Python 3.10 or newer was not found. Install Python and enable Add Python to PATH.'
    }

    $pythonVersion = & python -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"
    $versionParts = $pythonVersion.Trim().Split('.')
    if ([int]$versionParts[0] -lt 3 -or ([int]$versionParts[0] -eq 3 -and [int]$versionParts[1] -lt 10)) {
        throw 'Python 3.10 or newer is required.'
    }

    $venvPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $venvPython)) {
        Write-Host 'Creating the Python environment...'
        & python -m venv (Join-Path $PSScriptRoot '.venv')
        if ($LASTEXITCODE -ne 0) { throw 'Could not create the Python environment.' }
    }

    if (-not (Test-Path -LiteralPath (Join-Path $PSScriptRoot '.venv\flask-ready'))) {
        Write-Host 'Installing Flask...'
        & $venvPython -m pip install -r (Join-Path $PSScriptRoot 'requirements.txt')
        if ($LASTEXITCODE -ne 0) { throw 'Could not install Flask. Check your internet connection.' }
        New-Item -ItemType File -Path (Join-Path $PSScriptRoot '.venv\flask-ready') -Force | Out-Null
    }

    Write-Host 'Starting the Flask app...'
    Write-Host 'Open http://127.0.0.1:5000 in your browser.'
    Write-Host 'Press Ctrl+C in this window to stop the app.'
    & $venvPython (Join-Path $PSScriptRoot 'app.py')
    if ($LASTEXITCODE -ne 0) { throw 'The Flask server stopped with an error.' }
} catch {
    Write-Host $_.Exception.Message -ForegroundColor Red
    exit 1
}
