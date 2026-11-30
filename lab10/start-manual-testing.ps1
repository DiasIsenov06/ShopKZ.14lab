param([ValidateRange(3200,3299)][int]$Port = 3200)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$sessionName = 'manual-' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff') + '-' + [guid]::NewGuid().ToString('N').Substring(0,6)
$sessionDirectory = Join-Path $PSScriptRoot ('manual/' + $sessionName)
New-Item -ItemType Directory -Path $sessionDirectory | Out-Null
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'test-cases.csv') -Destination (Join-Path $sessionDirectory 'manual-checklist.csv')
$priorValues = @{}
foreach ($name in @('PORT','SHOPKZ_DB_PATH','SESSION_SECRET')) { $priorValues[$name] = [Environment]::GetEnvironmentVariable($name, 'Process') }
Push-Location -LiteralPath $projectRoot
try {
  $env:PORT = [string]$Port
  $env:SHOPKZ_DB_PATH = Join-Path $sessionDirectory 'shopkz-manual.db'
  $env:SESSION_SECRET = 'lab10-manual-' + [guid]::NewGuid().ToString('N')
  [PSCustomObject]@{date=(Get-Date).ToString('o');url=('http://localhost:'+$Port);database=$env:SHOPKZ_DB_PATH;status='Manual checklist not executed yet'} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $sessionDirectory 'session.json') -Encoding UTF8
  Write-Host ('Manual testing URL: http://localhost:' + $Port)
  Write-Host ('Fill in your actual results here: ' + (Join-Path $sessionDirectory 'manual-checklist.csv'))
  Write-Host 'The real shopkz.db is not used. Stop this server with Ctrl+C.'
  npm.cmd start
  if ($LASTEXITCODE -ne 0) { throw 'The manual test server did not finish successfully. Check its console output.' }
} finally {
  foreach ($name in $priorValues.Keys) { [Environment]::SetEnvironmentVariable($name, $priorValues[$name], 'Process') }
  Pop-Location
}
