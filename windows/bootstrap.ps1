<#
.SYNOPSIS
    Windows bootstrap: install Alacritty, JetBrainsMono Nerd Font, and Ubuntu-26.04 in WSL.

.DESCRIPTION
    Run from PowerShell on a fresh Windows machine. Installs Alacritty and
    JetBrainsMono Nerd Font (winget, or Scoop per user on accounts without
    admin rights), then installs Ubuntu-26.04 via WSL.

    WSL setup is two-phase with a readiness probe (wsl --status):
      - If WSL is already ready, jumps straight to the distro install.
      - Otherwise enables WSL features (wsl --install --no-distribution) first,
        then re-probes. If the probe still fails, features were just enabled and
        Windows needs a reboot — the script prints a clear message and stops
        before wasting the distro download.

    Safe to run twice — winget steps no-op on already-installed packages, and
    the WSL phase resumes correctly after a reboot.

.NOTES
    See the top-level README.md "Windows bootstrap" section for the GitHub one-liner.
#>

[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'

# winget's progress bars emit UTF-8 block characters. Switch the console host
# codepage to UTF-8 (chcp 65001) so they render correctly instead of as mojibake.
# Windows PowerShell 5.1 defaults to a legacy OEM codepage (typically 437/850),
# which is what causes the rûêrûêr garbage. Setting [Console]::OutputEncoding
# alone is not enough — that only affects PowerShell's own writes, not winget's.
$null = & chcp.com 65001
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

function Write-Step {
    param([string]$Message)
    Write-Host ""
    Write-Host "==> $Message" -ForegroundColor Cyan
}

function Invoke-Winget {
    param(
        [Parameter(Mandatory)] [string]$Id,
        [string]$Label = $Id
    )
    Write-Host "  Installing $Label ($Id)..."
    # Don't pipe winget through Out-Host — the pipeline buffers line-by-line and
    # breaks the in-place spinner/progress bar (each frame ends up on its own line).
    # Letting winget write straight to the console preserves its \r overwrites.
    & winget install --id $Id --exact --silent `
        --accept-package-agreements --accept-source-agreements
    $code = $LASTEXITCODE
    # winget returns 0 on success, -1978335189 (0x8A15002B) if already installed.
    if ($code -ne 0 -and $code -ne -1978335189) {
        Write-Warning "winget install of $Id returned exit code $code (continuing)"
    }
}

function Test-CanElevate {
    # A standard user's token has no local Administrators SID at all; an
    # admin's unelevated token still lists it as deny-only, so this is true for
    # anyone a UAC prompt would let through.
    return [bool](& whoami.exe /groups | Select-String -SimpleMatch 'S-1-5-32-544')
}

function Get-ScoopRoot {
    if ($env:SCOOP) { return $env:SCOOP }
    return Join-Path $env:USERPROFILE 'scoop'
}

function Test-ScoopApp {
    param([Parameter(Mandatory)] [string]$App)
    return Test-Path (Join-Path (Get-ScoopRoot) "apps\$App\current")
}

$script:scoopSynced = $false

function Invoke-Retry {
    # Some networks drop connections intermittently; a later attempt usually
    # gets through. $Action and $Succeeded run in this function's scope and see
    # the caller's variables through it, so this function's own names must not
    # shadow theirs (hence -Step, not -Label). $Action's output goes to the
    # console so it can't leak into the return value.
    param(
        [Parameter(Mandatory)] [string]$Step,
        [Parameter(Mandatory)] [scriptblock]$Action,
        [Parameter(Mandatory)] [scriptblock]$Succeeded,
        [int]$Attempts = 3,
        [int]$DelaySeconds = 5
    )
    for ($attempt = 1; $attempt -le $Attempts; $attempt++) {
        $global:LASTEXITCODE = 0
        & $Action | Out-Host
        if (& $Succeeded) { return $true }
        if ($attempt -lt $Attempts) {
            Write-Warning "$Step failed (attempt $attempt of $Attempts); retrying in $DelaySeconds seconds..."
            Start-Sleep -Seconds $DelaySeconds
        }
    }
    Write-Warning "$Step failed after $Attempts attempts (continuing)"
    return $false
}

function Invoke-Scoop {
    param(
        [Parameter(Mandatory)] [string]$Bucket,
        [Parameter(Mandatory)] [string]$App,
        [string]$Label = $App
    )
    # Scoop shells out to git; under 'Stop', Windows PowerShell 5.1 turns its
    # stderr chatter into terminating errors.
    $ErrorActionPreference = 'Continue'
    $root = Get-ScoopRoot
    if (-not $script:scoopSynced) {
        $null = Invoke-Retry -Step 'scoop update' `
            -Action { & scoop update } `
            -Succeeded { $LASTEXITCODE -eq 0 }
        $script:scoopSynced = $true
    }
    $bucketDir = Join-Path $root "buckets\$Bucket"
    if (-not (Test-Path $bucketDir)) {
        $added = Invoke-Retry -Step "scoop bucket add $Bucket" `
            -Action { & scoop bucket add $Bucket } `
            -Succeeded { Test-Path $bucketDir }
        if (-not $added) { return }
    }
    $null = Invoke-Retry -Step "scoop install/update $App" -Action {
        if (Test-ScoopApp -App $App) {
            Write-Host "  Updating $Label (scoop $App)..."
            & scoop update $App
        } else {
            # A download that dies mid-install leaves a version folder with no
            # 'current' link, which makes the next 'scoop install' refuse.
            if (Test-Path (Join-Path $root "apps\$App")) { & scoop uninstall $App }
            Write-Host "  Installing $Label (scoop $Bucket/$App)..."
            & scoop install "$Bucket/$App"
        }
    } -Succeeded { $LASTEXITCODE -eq 0 -and (Test-ScoopApp -App $App) }
}

function Install-App {
    # winget installs machine-wide and needs admin; Scoop installs per user.
    # Keep an app with whichever manager already owns it, and fall back to
    # Scoop only on accounts that can't elevate.
    param(
        [Parameter(Mandatory)] [string]$WingetId,
        [Parameter(Mandatory)] [string]$Bucket,
        [Parameter(Mandatory)] [string]$ScoopApp,
        [Parameter(Mandatory)] [string]$Label,
        [scriptblock]$OnDisk
    )
    $hasScoop = [bool](Get-Command scoop -ErrorAction SilentlyContinue)
    if ($hasScoop -and ((Test-ScoopApp -App $ScoopApp) -or -not $script:canElevate)) {
        # Windows keeps loaded font files locked until sign-out, so a Scoop
        # install or update over existing files fails on every file.
        if ($OnDisk -and (& $OnDisk)) {
            Write-Host "  $Label is already on disk - skipping (Windows locks loaded fonts)."
            return
        }
        Invoke-Scoop -Bucket $Bucket -App $ScoopApp -Label $Label
    } elseif ($script:canElevate) {
        Invoke-Winget -Id $WingetId -Label $Label
    } else {
        Write-Warning "Skipping ${Label}: winget needs admin rights this account doesn't have. Install Scoop (https://scoop.sh) and re-run to install it per user."
    }
}

function Test-WslReady {
    # Probe WSL readiness for the script's actual need: installing a WSL2
    # distro (Ubuntu-26.04). `wsl.exe --status` returns exit 0 in many states,
    # including:
    #   - Features fully disabled (prints both WSL1 + WSL2 errors).
    #   - Virtual Machine Platform active but the "Windows Subsystem for
    #     Linux" component not enabled (prints only a WSL1 warning; WSL2 is
    #     fully functional).
    # We only care about WSL2 blockers, so match the WSL2-specific strings
    # ("WSL2 is unable to start", any mention of "Virtual Machine Platform" —
    # both indicate VMP isn't active). WSL1-only warnings about the "Windows
    # Subsystem for Linux" component are ignored, since this script never uses
    # WSL1. WSL_UTF8 makes wsl.exe emit UTF-8 so the regex doesn't fight UTF-16.
    # Under Windows PowerShell 5.1, 'Stop' turns any redirected stderr line
    # from a native command into a terminating error, which would read as
    # "not ready".
    $ErrorActionPreference = 'Continue'
    try {
        $env:WSL_UTF8 = '1'
        $output = & wsl.exe --status 2>&1 | Out-String
        if ($LASTEXITCODE -ne 0) { return $false }
        if ($output -match 'WSL2 is unable to start|Virtual Machine Platform') {
            return $false
        }
        return $true
    } catch {
        return $false
    }
}

function Test-WslDistroInstalled {
    # Check if a named distro is already registered. Catches the case where a
    # previous failed `wsl --install -d <name>` left the distro registered (the
    # registration step happens BEFORE the VM creation step that may fail), so a
    # naive retry would hit ERROR_ALREADY_EXISTS even though the distro is fine.
    # WSL_UTF8=1 makes wsl.exe output UTF-8 instead of its default UTF-16, which
    # PowerShell otherwise renders with embedded null bytes.
    param([string]$Name)
    $ErrorActionPreference = 'Continue'
    try {
        $env:WSL_UTF8 = '1'
        $output = & wsl.exe --list --quiet 2>$null
        if ($LASTEXITCODE -ne 0) { return $false }
        return ($output -split "`r?`n" | ForEach-Object { $_.Trim() }) -contains $Name
    } catch {
        return $false
    }
}

if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
    Write-Error "winget is not installed. Install 'App Installer' from the Microsoft Store and re-run."
    return
}

$script:canElevate = Test-CanElevate

Write-Step "Installing Alacritty"
Install-App -WingetId 'Alacritty.Alacritty' -Bucket 'extras' -ScoopApp 'alacritty' -Label 'Alacritty'

Write-Step "Installing JetBrainsMono Nerd Font"
Install-App -WingetId 'DEVCOM.JetBrainsMonoNerdFont' -Bucket 'nerd-fonts' -ScoopApp 'JetBrainsMono-NF' -Label 'JetBrainsMono Nerd Font' -OnDisk {
    (Test-Path "$env:LOCALAPPDATA\Microsoft\Windows\Fonts\JetBrainsMonoNerdFont-Regular.ttf") -or
    (Test-Path "$env:windir\Fonts\JetBrainsMonoNerdFont-Regular.ttf")
}

Write-Step "Writing Alacritty config"
$alacrittyDir = Join-Path $env:APPDATA 'alacritty'
$alacrittyDst = Join-Path $alacrittyDir 'alacritty.toml'
$alacrittyUrl = 'https://raw.githubusercontent.com/christian-deleon/dotfiles/refs/heads/main/windows/alacritty.toml'
if (-not (Test-Path $alacrittyDir)) {
    New-Item -ItemType Directory -Path $alacrittyDir | Out-Null
}
$alacrittyNew = "$alacrittyDst.download"
Remove-Item -Path $alacrittyNew -Force -ErrorAction SilentlyContinue
$downloaded = Invoke-Retry -Step 'Alacritty config download' -Action {
    try {
        Invoke-WebRequest -Uri $alacrittyUrl -OutFile $alacrittyNew -UseBasicParsing
    } catch {
        Remove-Item -Path $alacrittyNew -Force -ErrorAction SilentlyContinue
        Write-Warning $_.Exception.Message
    }
} -Succeeded { Test-Path $alacrittyNew }
if ($downloaded) {
    if ((Test-Path $alacrittyDst) -and
        (Get-FileHash $alacrittyDst).Hash -ne (Get-FileHash $alacrittyNew).Hash) {
        $alacrittyBak = "$alacrittyDst.bak-$(Get-Date -Format 'yyyyMMdd-HHmmss')"
        Copy-Item -Path $alacrittyDst -Destination $alacrittyBak
        Write-Host "  Backed up existing config to $alacrittyBak"
    }
    Move-Item -Path $alacrittyNew -Destination $alacrittyDst -Force
    Write-Host "  Wrote $alacrittyDst"
} else {
    Write-Host "  Kept the existing config; re-run to try again."
}

$rebootRequired = $false
$distroInstalled = $false

Write-Step "Checking WSL readiness"
if (Test-WslReady) {
    Write-Host "  WSL is ready — skipping feature enable."
} else {
    Write-Host "  WSL not ready — enabling features (wsl --install --no-distribution)..."
    & wsl --install --no-distribution
    if (-not (Test-WslReady)) {
        $rebootRequired = $true
    }
}

if (-not $rebootRequired) {
    Write-Step "Installing Ubuntu-26.04 via WSL"
    if (Test-WslDistroInstalled -Name 'Ubuntu-26.04') {
        Write-Host "  Ubuntu-26.04 already registered — skipping install."
        $distroInstalled = $true
    } else {
        & wsl --install --distribution Ubuntu-26.04 --no-launch
        # Test-WslDistroInstalled runs wsl.exe too and overwrites $LASTEXITCODE.
        $installCode = $LASTEXITCODE
        if ($installCode -eq 0 -and (Test-WslDistroInstalled -Name 'Ubuntu-26.04')) {
            $distroInstalled = $true
        } elseif ($installCode -eq 0) {
            # `wsl --install --distribution` can return exit 0 while only
            # enabling features (printing "Changes will not be effective until
            # the system is rebooted") — same false-success class as the
            # readiness probe. Verify the distro is actually registered; if
            # not, treat the run as reboot-required so the final block prints
            # the reboot message instead of the success banner.
            $rebootRequired = $true
        }
    }
}

Write-Step "Done"
Write-Host ""
if ($rebootRequired) {
    Write-Host "WSL features have been enabled, but Windows needs a reboot to activate them." -ForegroundColor Yellow
    Write-Host "Reboot Windows, then re-run this script:" -ForegroundColor Yellow
    Write-Host "  irm https://raw.githubusercontent.com/christian-deleon/dotfiles/refs/heads/main/windows/bootstrap.ps1 | iex" -ForegroundColor Cyan
    Write-Host ""
} elseif (-not $distroInstalled) {
    Write-Host "Ubuntu-26.04 install did not complete cleanly." -ForegroundColor Yellow
    Write-Host "Common causes:" -ForegroundColor Yellow
    Write-Host "  - Hardware virtualization (VT-x/AMD-V) is disabled in BIOS/UEFI." -ForegroundColor Yellow
    Write-Host "  - WSL features were just enabled and Windows still needs a reboot." -ForegroundColor Yellow
    Write-Host "Fix the cause, then re-run this script." -ForegroundColor Yellow
    Write-Host ""
} else {
    Write-Host "Next steps:" -ForegroundColor Green
    Write-Host "  1. Launch the new Ubuntu app from the Start menu and finish the user setup."
    Write-Host "  2. Inside Ubuntu:"
    Write-Host "       git clone git@github.com:christian-deleon/dotfiles.git ~/.dotfiles"
    Write-Host "       cd ~/.dotfiles && ./install.sh"
    Write-Host ""
}
