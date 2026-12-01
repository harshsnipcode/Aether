# Convenience launcher for AETHER. Requires Node on PATH (or the bundled portable
# Node installation detected below) and Python 3.10+ with the backend requirements.

$root = Split-Path -Parent $MyInvocation.MyCommand.Path

$nodeDir = "C:\Users\HARSH\AppData\Local\Programs\node-v24.22.3-win-x64"
if (Test-Path $nodeDir) {
  $env:PATH = "$nodeDir;$env:PATH"
}

$backend = Start-Process -FilePath "python" `
  -ArgumentList @("-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000") `
  -WorkingDirectory (Join-Path $root "backend") -PassThru

$frontend = Start-Process -FilePath "npm" `
  -ArgumentList @("run", "dev") `
  -WorkingDirectory (Join-Path $root "frontend") -PassThru

Write-Host "AETHER backend  PID: $($backend.Id)  -> http://127.0.0.1:8000"
Write-Host "AETHER frontend PID: $($frontend.Id)  -> http://localhost:5173"
Write-Host "Close these processes to stop the simulation."
