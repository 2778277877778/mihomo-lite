[CmdletBinding()]
param(
    [string]$Target,
    [switch]$NoLaunch,
    [switch]$NoUi,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$SourceCore = Join-Path $ScriptDir "mihomo.exe"
$SourceWintun = Join-Path $ScriptDir "wintun.dll"
$LogPath = Join-Path $ScriptDir "install-core.log"

function Write-Log {
    param([string]$Message)
    $line = "[{0}] {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $Message
    try { Add-Content -Path $LogPath -Value $line -Encoding UTF8 } catch { }
    Write-Host $line
}

function Show-Error {
    param([string]$Message)
    Write-Log "ERROR: $Message"
    if ($DryRun -or $NoUi) { return }
    try {
        Add-Type -AssemblyName System.Windows.Forms
        [System.Windows.Forms.MessageBox]::Show($Message, "Mihomo Lite core installer", "OK", "Error") | Out-Null
    } catch { }
    exit 1
}

function Test-Admin {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object Security.Principal.WindowsPrincipal($identity)
    return $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Normalize-AppDir {
    param([string]$Path)
    if ([string]::IsNullOrWhiteSpace($Path)) { return $null }
    try {
        $full = [IO.Path]::GetFullPath($Path.Trim().Trim('"'))
    } catch { return $null }
    if (Test-Path (Join-Path $full "MihomoLite.exe")) {
        return (Resolve-Path $full).Path
    }
    if ((Split-Path $full -Leaf) -ieq "runtime" -and (Test-Path (Join-Path $full "mihomo.exe"))) {
        return (Split-Path $full -Parent)
    }
    $parent = Split-Path $full -Parent
    if ($parent -and (Test-Path (Join-Path $parent "MihomoLite.exe"))) {
        return (Resolve-Path $parent).Path
    }
    return $null
}

function Add-Candidate {
    param($List, [string]$Path)
    $app = Normalize-AppDir $Path
    if ($app -and -not $List.Contains($app)) { $List.Add($app) | Out-Null }
}

function Find-AppDir {
    $found = New-Object System.Collections.Generic.List[string]

    Get-Process -Name "MihomoLite" -ErrorAction SilentlyContinue | ForEach-Object {
        try { Add-Candidate $found (Split-Path $_.Path -Parent) } catch { }
    }

    $uninstallRoots = @(
        "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall",
        "HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall",
        "HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"
    )
    foreach ($root in $uninstallRoots) {
        if (-not (Test-Path $root)) { continue }
        Get-ChildItem $root -ErrorAction SilentlyContinue | ForEach-Object {
            try {
                $item = Get-ItemProperty $_.PSPath -ErrorAction Stop
                if ($item.DisplayName -notmatch "Mihomo Lite") { return }
                Add-Candidate $found $item.InstallLocation
                if ($item.DisplayIcon) {
                    $icon = [string]$item.DisplayIcon
                    $icon = ($icon -split ",")[0].Trim().Trim('"')
                    Add-Candidate $found (Split-Path $icon -Parent)
                }
                if ($item.UninstallString) {
                    $uninstall = [string]$item.UninstallString
                    $uninstall = ($uninstall -split " ")[0].Trim().Trim('"')
                    Add-Candidate $found (Split-Path $uninstall -Parent)
                }
            } catch { }
        }
    }

    $common = @(
        (Join-Path $env:LOCALAPPDATA "Programs\Mihomo Lite"),
        (Join-Path $env:ProgramFiles "Mihomo Lite")
    )
    $programFilesX86 = [Environment]::GetEnvironmentVariable("ProgramFiles(x86)")
    if ($programFilesX86) {
        $common += (Join-Path $programFilesX86 "Mihomo Lite")
    }
    foreach ($path in $common) { Add-Candidate $found $path }

    Add-Candidate $found $ScriptDir
    Add-Candidate $found (Split-Path $ScriptDir -Parent)

    if ($found.Count -eq 0) {
        $startMenu = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs"
        if (Test-Path $startMenu) {
            try {
                $shell = New-Object -ComObject WScript.Shell
                Get-ChildItem $startMenu -Recurse -Filter "*.lnk" -ErrorAction SilentlyContinue |
                    Where-Object { $_.Name -match "Mihomo" } | ForEach-Object {
                        try {
                            $shortcut = $shell.CreateShortcut($_.FullName)
                            if ($shortcut.TargetPath) {
                                Add-Candidate $found (Split-Path $shortcut.TargetPath -Parent)
                            }
                        } catch { }
                    }
            } catch { }
        }
    }

    if ($found.Count -gt 0) {
        Write-Log ("Detected Mihomo Lite: " + ($found -join "; "))
        return $found[0]
    }
    return $null
}

function Show-FolderPicker {
    try {
        Add-Type -AssemblyName System.Windows.Forms
        $dialog = New-Object System.Windows.Forms.FolderBrowserDialog
        $dialog.Description = "Select the Mihomo Lite folder (contains MihomoLite.exe)"
        $dialog.ShowNewFolderButton = $false
        if ($dialog.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK) {
            return (Normalize-AppDir $dialog.SelectedPath)
        }
    } catch { }
    return $null
}

if (-not (Test-Path $SourceCore)) {
    Show-Error "mihomo.exe is missing from the core package."
}

$appDir = if ($Target) { Normalize-AppDir $Target } else { Find-AppDir }
if (-not $appDir) {
    $appDir = Show-FolderPicker
}
if (-not $appDir) {
    Show-Error "Mihomo Lite was not found. Extract the app or choose its folder manually."
}

$appExe = Join-Path $appDir "MihomoLite.exe"
$runtimeDir = Join-Path $appDir "runtime"
$dataRoot = if ($env:MIHOMO_LITE_HOME) {
    [IO.Path]::GetFullPath($env:MIHOMO_LITE_HOME)
} else {
    Join-Path $env:LOCALAPPDATA "MihomoLite"
}
$dataCoreDir = Join-Path $dataRoot "core"
$programFiles = [Environment]::GetFolderPath("ProgramFiles")

Write-Log "Target: $appDir"
Write-Log "Source: $SourceCore"
Write-Log "Data core: $dataCoreDir"

if ($DryRun) {
    Write-Log "DRY RUN: no processes stopped and no files changed."
    exit 0
}

if ($appDir.StartsWith($programFiles, [StringComparison]::OrdinalIgnoreCase) -and -not (Test-Admin)) {
    Write-Log "Administrator rights are required for $appDir; requesting elevation..."
    try {
        $argLine = "-NoProfile -ExecutionPolicy Bypass -File " + [char]34 + $PSCommandPath + [char]34 + " -Target " + [char]34 + $appDir + [char]34
        if ($NoLaunch) { $argLine += " -NoLaunch" }
        Start-Process -FilePath "powershell.exe" -Verb RunAs -ArgumentList $argLine -ErrorAction Stop | Out-Null
        exit 0
    } catch {
        Show-Error "Administrator rights were not granted: $($_.Exception.Message)"
    }
}

$wasRunning = $false
try {
    $running = Get-Process -Name "MihomoLite" -ErrorAction SilentlyContinue |
        Where-Object { $_.Path -and (Split-Path $_.Path -Parent) -ieq $appDir }
    if ($running) {
        $wasRunning = $true
        Write-Log "Stopping the running app..."
        if (Test-Path $appExe) {
            Start-Process -FilePath $appExe -ArgumentList "--shutdown" -WindowStyle Hidden -Wait -ErrorAction SilentlyContinue
            Start-Sleep -Milliseconds 800
        }
        $running = Get-Process -Name "MihomoLite" -ErrorAction SilentlyContinue |
            Where-Object { $_.Path -and (Split-Path $_.Path -Parent) -ieq $appDir }
        if ($running) { $running | Stop-Process -Force -ErrorAction SilentlyContinue; Start-Sleep -Milliseconds 500 }
    }
} catch { Write-Log "Could not stop the app cleanly: $($_.Exception.Message)" }

$coreTargets = @(
    (Join-Path $runtimeDir "mihomo.exe"),
    (Join-Path $dataCoreDir "mihomo.exe")
)
try {
    Get-CimInstance Win32_Process -Filter "Name='mihomo.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.ExecutablePath -and ($coreTargets -contains $_.ExecutablePath) } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
} catch { Write-Log "Could not stop an old core: $($_.Exception.Message)" }

function Backup-File {
    param([string]$Path)
    if (Test-Path $Path) {
        $backup = "$Path.bak"
        Copy-Item $Path $backup -Force
        Write-Log "Backup: $backup"
    }
}

function Install-Copy {
    param([string]$Directory)
    New-Item -ItemType Directory -Force -Path $Directory | Out-Null
    $core = Join-Path $Directory "mihomo.exe"
    $wintun = Join-Path $Directory "wintun.dll"
    Backup-File $core
    Copy-Item $SourceCore $core -Force
    Write-Log "Installed: $core"
    if (Test-Path $SourceWintun) {
        Backup-File $wintun
        Copy-Item $SourceWintun $wintun -Force
        Write-Log "Installed: $wintun"
    }
}

try {
    Install-Copy $runtimeDir
    Install-Copy $dataCoreDir

    $settingsPath = Join-Path $dataRoot "settings.json"
    if (Test-Path $settingsPath) {
        $settings = Get-Content $settingsPath -Raw | ConvertFrom-Json
        if ($settings.PSObject.Properties.Name -contains "core_path" -and $settings.core_path) {
            Copy-Item $settingsPath "$settingsPath.bak" -Force
            $settings.core_path = Join-Path $dataCoreDir "mihomo.exe"
            $json = $settings | ConvertTo-Json -Depth 20
            [IO.File]::WriteAllText($settingsPath, $json, (New-Object Text.UTF8Encoding($false)))
            Write-Log "Updated settings core_path to the installed core."
        }
    }

    $version = (& (Join-Path $runtimeDir "mihomo.exe") -v 2>&1 | Out-String).Trim()
    if ($LASTEXITCODE -ne 0 -or $version -notmatch "Mihomo") {
        throw "The installed core did not pass its -v check: $version"
    }
    Write-Log "Verified: $version"
} catch {
    Show-Error "Core installation failed: $($_.Exception.Message)"
}

if ($wasRunning -and -not $NoLaunch) {
    try {
        Start-Process -FilePath $appExe -WorkingDirectory $appDir | Out-Null
        Write-Log "Restarted Mihomo Lite."
    } catch { Write-Log "Could not restart the app: $($_.Exception.Message)" }
}

if (-not $NoUi) {
try {
    Add-Type -AssemblyName System.Windows.Forms
    $message = "Mihomo core installed into:" + [Environment]::NewLine + $appDir + [Environment]::NewLine + [Environment]::NewLine + "Version: " + $version.Split([Environment]::NewLine)[0]
    [System.Windows.Forms.MessageBox]::Show($message, "Mihomo Lite core installer", "OK", "Information") | Out-Null
} catch { }
}
Write-Log "Done."
