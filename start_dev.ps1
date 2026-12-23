$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$apiRoot = Join-Path $root "apps\\market-api"
$frontendRoot = Join-Path $root "apps\\frontend-shell"
$venvLocalPython = Join-Path $apiRoot ".venv_local\\Scripts\\python.exe"
$venvPython = Join-Path $apiRoot ".venv\\Scripts\\python.exe"

if (Test-Path $venvLocalPython) {
    $apiLauncher = "& '$venvLocalPython' -m uvicorn app.main:app --app-dir '$apiRoot' --reload --reload-dir '$apiRoot\\app' --host 127.0.0.1 --port 8010"
} elseif (Test-Path $venvPython) {
    $apiLauncher = "& '$venvPython' -m uvicorn app.main:app --app-dir '$apiRoot' --reload --reload-dir '$apiRoot\\app' --host 127.0.0.1 --port 8010"
} elseif (Get-Command py -ErrorAction SilentlyContinue) {
    $apiLauncher = "py -3.11 -m uvicorn app.main:app --app-dir '$apiRoot' --reload --reload-dir '$apiRoot\\app' --host 127.0.0.1 --port 8010"
} elseif (Get-Command python -ErrorAction SilentlyContinue) {
    $apiLauncher = "python -m uvicorn app.main:app --app-dir '$apiRoot' --reload --reload-dir '$apiRoot\\app' --host 127.0.0.1 --port 8010"
} else {
    throw "Nao foi possivel localizar Python para subir a API."
}

Write-Host "Starting Market API on :8010"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$apiRoot'; $apiLauncher"

Write-Host "Starting Frontend Shell on :5173"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$frontendRoot'; npm run dev"

Write-Host "Done. Open http://127.0.0.1:5173"

