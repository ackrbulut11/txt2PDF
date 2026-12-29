# Opens txt2PDF. The first run also installs what it needs into .venv
# and puts an icon on the desktop. Double-click txt2PDF.cmd to run this file.

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root

$python = Join-Path $root '.venv\Scripts\python.exe'
$windowed = Join-Path $root '.venv\Scripts\pythonw.exe'  # Python without a console
$app = Join-Path $PSScriptRoot 'window.py'
$icon = Join-Path ([Environment]::GetFolderPath('Desktop')) 'txt2PDF.lnk'
$packages = Join-Path $PSScriptRoot 'requirements.txt'
$stamp = Join-Path $root '.venv\installed.txt'
$uv = Get-Command uv -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1

function Stop-WithMessage([string]$Message) {
    Write-Host "`n  $Message`n" -ForegroundColor Red
    exit 1
}

function Test-Python([string[]]$Command) {
    # True when this command starts a Python that every package supports
    $program = $Command[0]
    [string[]]$rest = @($Command | Select-Object -Skip 1)
    if (-not (Get-Command $program -CommandType Application -ErrorAction SilentlyContinue)) { return $false }
    $ErrorActionPreference = 'Continue'
    & $program @rest -c 'import sys; sys.exit(not (3, 11) <= sys.version_info < (3, 16))' 2>$null | Out-Null
    return $LASTEXITCODE -eq 0
}

function New-Environment {
    if ($uv) {
        & $uv.Source venv --quiet --clear --seed --python '>=3.11,<3.16' .venv
    }
    # Without uv, or when it fails, look for an installed Python
    if (-not $uv -or $LASTEXITCODE -ne 0) {
        $choices = @(@('py', '-3'), @('py', '-3.15'), @('py', '-3.14'), @('py', '-3.13'), @('py', '-3.12'), @('py', '-3.11'), @('python'), @('python3'))
        $found = $choices | Where-Object { Test-Python $_ } | Select-Object -First 1
        if (-not $found) {
            Stop-WithMessage 'txt2PDF needs Python 3.11 to 3.15. Get it from https://www.python.org/downloads/ and run this file again.'
        }
        $program = @($found)[0]
        [string[]]$rest = @($found | Select-Object -Skip 1)
        & $program @rest -m venv --clear .venv
    }
    if ($LASTEXITCODE -ne 0) { Stop-WithMessage 'Python could not be set up. See the message above.' }
}

function Add-DesktopIcon {
    # The app works without the icon, so a problem here must not stop it
    try {
        $shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut($icon)
        $shortcut.TargetPath = $windowed
        $shortcut.Arguments = "`"$app`""
        $shortcut.WorkingDirectory = $root
        $shortcut.IconLocation = Join-Path $PSScriptRoot 'web\icon.ico'
        $shortcut.Description = 'Turn TXT and Markdown files into PDFs'
        $shortcut.Save()
    }
    catch {
        Write-Host '  The desktop icon could not be added. Open txt2PDF.cmd to start the app.'
    }
}

$wanted = (Get-FileHash -LiteralPath $packages).Hash
$isFirst = -not (Test-Path -LiteralPath $stamp)
$ready = (Test-Python @($python)) -and -not $isFirst -and
    ((Get-Content -LiteralPath $stamp -TotalCount 1) -eq $wanted)

if (-not $ready) {
    Write-Host "`n  Setting up txt2PDF. This is needed only once..."
    # Without the stamp the last setup did not finish, so start again
    if ($isFirst -or -not (Test-Python @($python))) { New-Environment }
    if ($uv) {
        & $uv.Source pip install --quiet --python $python -r $packages
    }
    if (-not $uv -or $LASTEXITCODE -ne 0) {
        & $python -m pip install --quiet --disable-pip-version-check -r $packages
    }
    if ($LASTEXITCODE -ne 0) { Stop-WithMessage 'The setup did not finish. Check your internet connection, close txt2PDF if it is open, and run this file again.' }
    Set-Content -LiteralPath $stamp -Value $wanted
}

# The first run adds the icon. Later runs only correct it, in case the folder was
# moved. A deleted icon stays deleted.
if ($isFirst -or (Test-Path -LiteralPath $icon)) { Add-DesktopIcon }

Start-Process -FilePath $windowed -ArgumentList "`"$app`"" -WorkingDirectory $root
