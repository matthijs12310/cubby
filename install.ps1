# Modal Cloud Gaming - one-step installer for Windows (PowerShell 5.1+).
#
#   irm https://raw.githubusercontent.com/matthijs12310/modal-cloud-gaming/main/install.ps1 | iex
#
# Checks for git and uv, offers to install what is missing, gets the repo
# (or uses the folder it runs in), then starts setup.py.
# Wrapped in a script block so `return` never closes the user's window.

& {
    $ErrorActionPreference = 'Stop'
    $ProgressPreference = 'SilentlyContinue'
    $Repo = 'matthijs12310/modal-cloud-gaming'
    $RepoUrl = "https://github.com/$Repo.git"
    $Dir = if ($env:MCG_DIR) { $env:MCG_DIR } else { 'modal-cloud-gaming' }
    $Log = Join-Path $env:TEMP 'mcg-install.log'
    Remove-Item $Log -ErrorAction SilentlyContinue

    $Tick = [char]0x2713; $Cross = [char]0x2717; $Logo = [char]0x25C6
    function Ok($m)   { Write-Host "  $Tick " -ForegroundColor Green -NoNewline; Write-Host $m }
    function Info($m) { Write-Host "  $m" -ForegroundColor DarkGray }
    function Fail($m) {
        Write-Host ''
        Write-Host "  $Cross " -ForegroundColor Red -NoNewline; Write-Host $m
        if (Test-Path $Log) {
            Write-Host ''
            Get-Content $Log -Tail 12 | ForEach-Object { Write-Host "    $_" }
            Write-Host ''
            Write-Host "    Full log: $Log" -ForegroundColor DarkGray
        }
        Write-Host ''
    }
    function Has($c)  { [bool](Get-Command $c -ErrorAction SilentlyContinue) }
    function Ask($q) {
        Write-Host '  ? ' -ForegroundColor DarkGray -NoNewline
        Write-Host "$q " -NoNewline
        $a = Read-Host '(Y/n)'
        return ($a -notmatch '^[nN]')
    }
    function Update-PathFromSystem {
        $m = [Environment]::GetEnvironmentVariable('Path', 'Machine')
        $u = [Environment]::GetEnvironmentVariable('Path', 'User')
        $env:Path = "$m;$u;$env:Path"
    }
    # Run a native command quietly, append its output to the log, return success.
    function Invoke-Quiet([scriptblock]$Block) {
        $old = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
        try { & $Block *>> $Log; return ($LASTEXITCODE -eq 0 -or $null -eq $LASTEXITCODE) }
        catch { $_ | Out-File $Log -Append; return $false }
        finally { $ErrorActionPreference = $old }
    }

    Write-Host ''
    Write-Host "  $Logo " -ForegroundColor Green -NoNewline; Write-Host 'Modal Cloud Gaming'
    Write-Host ''

    # -- 1. project files ----------------------------------------------------
    $here = (Test-Path 'setup.py') -and (Test-Path 'dash_app.py')
    if ($here) {
        $Root = (Get-Location).Path
        Ok 'Using this folder'
    } else {
        if (-not (Has git)) {
            if ((Has winget) -and (Ask 'git is missing. Install it?')) {
                Info 'Installing git with winget...'
                $null = Invoke-Quiet { winget install --id Git.Git -e --silent --accept-source-agreements --accept-package-agreements }
                Update-PathFromSystem
                if (Has git) { Ok 'Installed git' } else { Info 'Could not install git. Downloading without it.' }
            }
        }

        if ((Test-Path (Join-Path $Dir '.git')) -and (Has git)) {
            if (Invoke-Quiet { git -C $Dir pull -q --ff-only }) { Ok "Updated $Dir" }
            else { Info 'Update failed. Using the files you have.' }
        } elseif (Test-Path (Join-Path $Dir 'setup.py')) {
            Ok "Using $Dir"
        } elseif (Has git) {
            # Git for Windows opens a browser sign-in by itself if the repo is private.
            Info 'Downloading...'
            git clone -q $RepoUrl $Dir
            if ($LASTEXITCODE -ne 0) { Fail "Could not download $RepoUrl"; return }
            Ok 'Downloaded'
        } else {
            $zip = Join-Path $env:TEMP 'mcg.zip'
            $tmp = Join-Path $env:TEMP 'mcg-src'
            try {
                Invoke-WebRequest "https://github.com/$Repo/archive/refs/heads/main.zip" -OutFile $zip -UseBasicParsing
                Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
                Expand-Archive $zip $tmp -Force
                Move-Item (Get-ChildItem $tmp | Select-Object -First 1).FullName $Dir
                Remove-Item $zip, $tmp -Recurse -Force -ErrorAction SilentlyContinue
                Ok 'Downloaded'
            } catch {
                Fail 'Download failed. Install git (winget install Git.Git) and run this again.'
                return
            }
        }
        $Root = (Resolve-Path $Dir).Path
    }

    # -- 2. uv (brings Python + Modal) ---------------------------------------
    $uvBin = Join-Path $env:USERPROFILE '.local\bin'
    if (-not (Has uv) -and (Test-Path (Join-Path $uvBin 'uv.exe'))) { $env:Path = "$uvBin;$env:Path" }
    if (-not (Has uv)) {
        if (-not (Ask 'uv is missing (it runs Python + Modal for you). Install it?')) {
            Fail 'uv is needed. See https://docs.astral.sh/uv/'
            return
        }
        Info 'Installing uv...'
        $ok = Invoke-Quiet { powershell -NoProfile -ExecutionPolicy ByPass -Command 'irm https://astral.sh/uv/install.ps1 | iex' }
        $env:Path = "$uvBin;$env:Path"
        if (-not $ok -or -not (Has uv)) { Fail 'Could not install uv.'; return }
        Ok 'Installed uv'
    }

    Push-Location $Root
    try {
        Info 'Preparing Python + Modal...'
        if (-not (Invoke-Quiet { uv sync -q })) { Fail 'uv sync failed.'; return }
        Ok 'Python + Modal ready'

        # -- 3. setup ---------------------------------------------------------
        $env:MCG_BOOTSTRAPPED = '1'
        uv run -q setup.py @args
    } finally {
        Remove-Item Env:MCG_BOOTSTRAPPED -ErrorAction SilentlyContinue
        Pop-Location
    }
} @args
