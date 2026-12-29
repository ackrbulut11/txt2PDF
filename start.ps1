# Starts txt2PDF. The first run also installs what it needs into .venv.
# Usage: .\start.ps1 [-NoBrowser]

param([switch]$NoBrowser)

$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot

$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$stamp = Join-Path $PSScriptRoot '.venv\installed.txt'
$uv = Get-Command uv -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1

function Stop-WithMessage([string]$Message) {
    Write-Host "`n  $Message`n" -ForegroundColor Red
    exit 1
}

function Test-Python([string[]]$Command) {
    # True when this command starts Python 3.11 or newer
    $program = $Command[0]
    [string[]]$rest = @($Command | Select-Object -Skip 1)
    if (-not (Get-Command $program -CommandType Application -ErrorAction SilentlyContinue)) { return $false }
    $ErrorActionPreference = 'Continue'
    & $program @rest -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>$null | Out-Null
    return $LASTEXITCODE -eq 0
}

function New-Environment {
    if ($uv) {
        & $uv.Source venv --quiet --clear --python '>=3.11' .venv
    }
    else {
        $choices = @(@('py', '-3'), @('py', '-3.14'), @('py', '-3.13'), @('py', '-3.12'), @('py', '-3.11'), @('python'), @('python3'))
        $found = $choices | Where-Object { Test-Python $_ } | Select-Object -First 1
        if (-not $found) {
            Stop-WithMessage 'txt2PDF needs Python 3.11 or newer. Get it from https://www.python.org/downloads/ and run this file again.'
        }
        $program = @($found)[0]
        [string[]]$rest = @($found | Select-Object -Skip 1)
        & $program @rest -m venv --clear .venv
    }
    if ($LASTEXITCODE -ne 0) { Stop-WithMessage 'Python could not be set up. See the message above.' }
}

$wanted = (Get-FileHash -LiteralPath 'requirements.txt').Hash
$ready = (Test-Python @($python)) -and (Test-Path -LiteralPath $stamp) -and
    ((Get-Content -LiteralPath $stamp -TotalCount 1) -eq $wanted)

if (-not $ready) {
    Write-Host "`n  Setting up txt2PDF. This is needed only once..."
    if (-not (Test-Python @($python))) { New-Environment }
    if ($uv) {
        & $uv.Source pip install --quiet --python $python -r requirements.txt
    }
    else {
        & $python -m pip install --quiet --disable-pip-version-check -r requirements.txt
    }
    if ($LASTEXITCODE -ne 0) { Stop-WithMessage 'The setup did not finish. Check your internet connection and run this file again.' }
    Set-Content -LiteralPath $stamp -Value $wanted
}

$options = @()
if ($NoBrowser) { $options += '--no-browser' }
& $python app.py @options
exit $LASTEXITCODE
