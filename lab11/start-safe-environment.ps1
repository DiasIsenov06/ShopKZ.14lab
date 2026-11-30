param([ValidateRange(1024,65535)][int]$Port=3111)
$ErrorActionPreference='Stop'
$lab11Python=Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if(-not(Test-Path -LiteralPath $lab11Python)){throw 'Install lab11 dependencies as described in README_RU.md first.'}
& $lab11Python (Join-Path $PSScriptRoot 'prepare_environment.py') --serve --port $Port
exit $LASTEXITCODE
