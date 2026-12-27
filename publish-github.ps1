[CmdletBinding()]
param(
    [switch]$PreflightOnly
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$root = (Resolve-Path -LiteralPath $PSScriptRoot).Path
Set-Location -LiteralPath $root
$repositoryName = 'panda-mirror'
$description = 'Free, open-source, cross-platform Android screen mirroring application; iOS support is not implemented.'
$expectedFiles = @(
    'CONTRIBUTING.md',
    'CHANGELOG.md',
    'README.md',
    'LICENSE',
    '.gitignore',
    'SECURITY.md',
    'THIRD_PARTY_NOTICES.md',
    'panda_mirror.py',
    'panda_mirror_core.py',
    'panda_mirror.spec',
    'panda-mirror.iss',
    'pyproject.toml',
    'publish-github.ps1',
    '.github\workflows\release.yml',
    'tests\test_support.py',
    'tools\__init__.py',
    'tools\check_secrets.py',
    'tools\fetch_runtime.py',
    'tools\write_release_config.py'
)

function Invoke-Checked {
    param(
        [Parameter(Mandatory)][string]$Command,
        [Parameter(Mandatory)][string[]]$Arguments,
        [Parameter(Mandatory)][string]$FailureMessage
    )
    & $Command @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw $FailureMessage
    }
}

function Get-ProjectVersion {
    $projectText = [System.IO.File]::ReadAllText((Join-Path $root 'pyproject.toml'))
    $versionMatch = [regex]::Match($projectText, '(?m)^version\s*=\s*"([^"]+)"\s*$')
    if (-not $versionMatch.Success) {
        throw 'Could not read the project version from pyproject.toml.'
    }
    return $versionMatch.Groups[1].Value
}

function Get-PublishableFiles {
    $files = Get-ChildItem -LiteralPath $root -Force -File -Recurse |
        Where-Object {
            $relative = $_.FullName.Substring($root.Length).TrimStart('\')
            $relative -notmatch '(^|\\)(\.git|__pycache__|\.venv|venv|build|node_modules|vendor)(\\|$)' -and
            $relative -notmatch '(^|\\)\.env[^\\]*$|(^|\\)\.credentials(\\|$)|\.(pem|p12|pfx|key)$' -and
            $relative -ne 'release_config.json' -and
            $relative -notlike 'dist\*'
        }
    return @($files | ForEach-Object { $_.FullName.Substring($root.Length).TrimStart('\') } | Sort-Object)
}

if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    throw 'Git was not found. Install Git for Windows and rerun this script.'
}
if (-not (Get-Command gh -ErrorAction SilentlyContinue)) {
    throw 'GitHub CLI (gh) was not found. Install GitHub CLI and rerun this script.'
}

$authenticated = $false
& gh auth status *> $null
$authenticated = ($LASTEXITCODE -eq 0)
if (-not $authenticated) {
    if ($PreflightOnly) {
        throw 'GitHub authentication is missing. Run `gh auth login --web --hostname github.com --git-protocol https`, then rerun preflight.'
    }
    Write-Host 'GitHub authentication is required. The official browser login will be used; do not enter credentials in this script.'
    $loginApproval = Read-Host 'Type LOGIN to start GitHub CLI browser authorization'
    if ($loginApproval -cne 'LOGIN') {
        throw 'GitHub authorization was not started.'
    }
    Invoke-Checked -Command 'gh' -Arguments @('auth', 'login', '--web', '--hostname', 'github.com', '--git-protocol', 'https') -FailureMessage 'GitHub browser authorization failed.'
}

$accountJson = & gh api user --jq '{id,login,name}'
if ($LASTEXITCODE -ne 0) {
    throw 'Could not identify the authenticated GitHub account.'
}
$account = $accountJson | ConvertFrom-Json
if (-not $account.login -or -not $account.id) {
    throw 'The authenticated GitHub account response was incomplete.'
}
$owner = [string]$account.login
$repositoryUrl = "https://github.com/$owner/$repositoryName"
$gitUrl = "$repositoryUrl.git"

$projectVersion = Get-ProjectVersion
$issText = [System.IO.File]::ReadAllText((Join-Path $root 'panda-mirror.iss'))
$issVersion = [regex]::Match($issText, '(?m)^#define AppVersion "([^"]+)"\r?$')
if (-not $issVersion.Success -or $issVersion.Groups[1].Value -ne $projectVersion) {
    throw 'The Inno Setup version does not match pyproject.toml.'
}
$changelog = [System.IO.File]::ReadAllText((Join-Path $root 'CHANGELOG.md'))
if ($changelog -notmatch [regex]::Escape("## [$projectVersion]")) {
    throw "CHANGELOG.md must have a heading for version $projectVersion."
}

$checksumRelative = 'dist\SHA256SUMS.txt'
$checksumPath = Join-Path $root $checksumRelative
if (-not (Test-Path -LiteralPath $checksumPath -PathType Leaf)) {
    throw "Missing $checksumRelative."
}
$checksumText = [System.IO.File]::ReadAllText($checksumPath)
$checksumLines = @([regex]::Matches($checksumText, '(?m)^([a-fA-F0-9]{64})\s+([A-Za-z0-9._-]+)\s*$'))
if ($checksumLines.Count -ne 1) {
    throw 'SHA256SUMS.txt must contain exactly one safe installer entry.'
}
$checksumRecord = $checksumLines[0]
$installerName = $checksumRecord.Groups[2].Value
if ($installerName -ne "PandaMirror-Setup-$projectVersion-win-x64.exe") {
    throw 'The checksum entry does not name the current versioned Windows installer.'
}
$installerRelative = "dist\$installerName"
$installerPath = Join-Path $root $installerRelative
if (-not (Test-Path -LiteralPath $installerPath -PathType Leaf)) {
    throw "Missing Windows installer $installerRelative."
}
$actualHash = (Get-FileHash -LiteralPath $installerPath -Algorithm SHA256).Hash.ToLowerInvariant()
if ($actualHash -ne $checksumRecord.Groups[1].Value.ToLowerInvariant()) {
    throw 'The Windows installer SHA-256 does not match SHA256SUMS.txt.'
}
$installerSignature = Get-AuthenticodeSignature -LiteralPath $installerPath
if ($installerSignature.Status -notin @('Valid', 'NotSigned')) {
    throw "Windows installer signature check failed: $($installerSignature.Status)."
}
if ($installerSignature.Status -eq 'NotSigned') {
    Write-Warning 'The Windows installer is unsigned; this is stated in README.md.'
}

$pythonCommand = $null
$pythonPrefix = @()
$pythonProbeExit = 1
$python = Get-Command python -ErrorAction SilentlyContinue
if ($python) {
    $pythonCommand = $python.Source
    $pythonPrefix = @('-B')
}
$pythonVersionOutput = $null
if ($pythonCommand) {
    $pythonVersionOutput = & $pythonCommand @pythonPrefix --version 2>&1
    $pythonProbeExit = $LASTEXITCODE
}
$pythonVersionMatch = [regex]::Match([string]$pythonVersionOutput, 'Python\s+(\d+)\.(\d+)')
if ($pythonProbeExit -ne 0 -or -not $pythonVersionMatch.Success) {
    $pythonLauncher = Get-Command py -ErrorAction SilentlyContinue
    if ($pythonLauncher) {
        $pythonCommand = $pythonLauncher.Source
        $pythonPrefix = @('-3', '-B')
        $pythonVersionOutput = & $pythonCommand @pythonPrefix --version 2>&1
        $pythonProbeExit = $LASTEXITCODE
        $pythonVersionMatch = [regex]::Match([string]$pythonVersionOutput, 'Python\s+(\d+)\.(\d+)')
    }
}
if ($pythonProbeExit -ne 0 -or -not $pythonVersionMatch.Success) {
    throw 'Python 3.11+ is needed for the maintainer test suite; no working Python runtime or launcher was found.'
}
$pythonMajor = [int]$pythonVersionMatch.Groups[1].Value
$pythonMinor = [int]$pythonVersionMatch.Groups[2].Value
if ($pythonMajor -lt 3 -or ($pythonMajor -eq 3 -and $pythonMinor -lt 11)) {
    throw 'Python 3.11 or newer is required for the maintainer test suite.'
}

$scannerArguments = @($pythonPrefix) + @('tools/check_secrets.py')
Invoke-Checked -Command $pythonCommand -Arguments $scannerArguments -FailureMessage 'Secret scan failed.'
$testOutput = & $pythonCommand @pythonPrefix -m unittest discover -s tests -v 2>&1
$testExitCode = $LASTEXITCODE
$testOutput | ForEach-Object { Write-Host $_ }
if ($testExitCode -ne 0) {
    throw "Test suite failed with exit code $testExitCode."
}
if (($testOutput | Out-String) -notmatch 'Ran\s+\d+\s+tests?') {
    throw 'The test runner did not report a completed test count.'
}

$repoExists = $false
$repoInfo = $null
$repoProbe = (& gh api "repos/$owner/$repositoryName" 2>&1 | Out-String)
$repoProbeExit = $LASTEXITCODE
if ($repoProbeExit -eq 0) {
    $repoInfo = $repoProbe | ConvertFrom-Json
    $repoExists = $true
}
elseif ($repoProbe -match '"status"\s*:\s*"?404"?') {
    $repoExists = $false
}
else {
    throw 'Could not safely determine whether the GitHub repository already exists; no publication will be attempted.'
}

$gitInitialized = Test-Path -LiteralPath (Join-Path $root '.git')
if ($repoExists) {
    if ($repoInfo.visibility -ne 'public') {
        throw 'A repository with this name already exists but is not public. This script will not change its visibility.'
    }
    if ($repoInfo.description -ne $description) {
        throw 'A repository with this name already exists with a different description. Inspect it manually; this script will not modify it.'
    }
    if ($repoInfo.default_branch -and $repoInfo.default_branch -ne 'main' -and $repoInfo.size -gt 0) {
        throw 'The existing repository uses a non-main default branch. Inspect it and reconcile branches manually; this script will not retarget or overwrite it.'
    }
}
if ($repoExists -and $repoInfo.size -gt 0 -and -not $gitInitialized) {
    throw 'The existing GitHub repository is non-empty, and this folder has no Git history to compare. Inspect and integrate it manually before publishing.'
}
$originUrl = $null
$remoteHasHistory = $false
if ($gitInitialized) {
    $changedOutput = & git status --porcelain --untracked-files=all
    if ($LASTEXITCODE -ne 0) {
        throw 'Could not inspect local Git changes.'
    }
    $changedPaths = @($changedOutput | ForEach-Object {
        if ($_.Length -gt 3) { $_.Substring(3).Trim('"') }
    })
    $applicationCodeChanged = [bool]($changedPaths | Where-Object {
        $_ -match '^(panda_mirror\.py|panda_mirror_core\.py|panda_mirror\.spec|panda-mirror\.iss|tools/(fetch_runtime|write_release_config)\.py)$'
    })
    if ($applicationCodeChanged) {
        & git rev-parse --verify HEAD *> $null
        if ($LASTEXITCODE -eq 0) {
            $previousProject = & git show HEAD:pyproject.toml 2>$null
            if ($LASTEXITCODE -eq 0) {
                $previousVersionMatch = [regex]::Match(($previousProject -join "`n"), '(?m)^version\s*=\s*"([^"]+)"\s*$')
                if (-not $previousVersionMatch.Success -or $previousVersionMatch.Groups[1].Value -eq $projectVersion) {
                    throw 'Application code changed without a pyproject.toml version bump. Update the version and CHANGELOG.md before publishing.'
                }
                if ('CHANGELOG.md' -notin $changedPaths) {
                    throw 'Application code changed without a CHANGELOG.md update.'
                }
            }
        }
    }
    & git remote get-url origin *> $null
    if ($LASTEXITCODE -eq 0) {
        $originUrl = (& git remote get-url origin).Trim()
        if ($originUrl -match '://[^/]*@') {
            throw 'The Git remote appears to contain embedded credentials; remove them before publishing.'
        }
        if ($originUrl.TrimEnd('/') -ne $gitUrl) {
            throw 'The existing origin is not the authenticated account repository; refusing to change or push it.'
        }
    }
    & git ls-remote --heads $gitUrl *> $null
    if ($LASTEXITCODE -ne 0) {
        throw 'Could not safely inspect the existing remote branch history.'
    }
    $remoteRefs = & git ls-remote --heads $gitUrl
    $remoteHasHistory = [bool]($remoteRefs | Where-Object { $_ -match '\srefs/heads/' })
    if ($remoteHasHistory -and -not $originUrl) {
        throw 'The repository already has branch history but this project has no matching origin. Inspect and integrate that history manually; this script will not overwrite it.'
    }
}
if ($repoExists -and $remoteHasHistory -and -not $gitInitialized) {
    throw 'The existing GitHub repository has history and this folder is not a Git checkout. Inspect and integrate it manually before publishing.'
}

$publishFiles = Get-PublishableFiles
foreach ($required in $expectedFiles) {
    if ($required -notin $publishFiles) {
        throw "Expected project file is missing from the publish set: $required"
    }
}
if ($installerRelative -in $publishFiles -or $checksumRelative -in $publishFiles) {
    throw 'The local installer and checksum must remain excluded from this source publication.'
}

Write-Host ''
Write-Host "Project: $root"
Write-Host "Authenticated account: $owner"
Write-Host "Repository: $repositoryUrl"
Write-Host 'Visibility: PUBLIC'
Write-Host "Description: $description"
Write-Host "Project version: $projectVersion"
Write-Host "Installer SHA-256: $actualHash"
Write-Host 'The verified local installer and checksum are excluded until the third-party binary license inventory is complete.'
if ($repoExists) {
    Write-Host "Existing repository: $($repoInfo.html_url) ($($repoInfo.visibility)); it was inspected and will not be overwritten."
}
else {
    Write-Host 'Existing repository: not found for the authenticated account.'
}
Write-Host "Files to publish ($($publishFiles.Count)):"
$publishFiles | ForEach-Object { Write-Host "  $_" }
Write-Host ''
Write-Warning 'The current third-party notices say the per-release dependency/license inventory still needs review. The README also states iOS is unsupported.'
if ($PreflightOnly) {
    Write-Host 'Preflight only: no Git repository was initialized, no repository was created, and nothing was committed or pushed.'
    $global:LASTEXITCODE = 0
    return
}

$approval = Read-Host "Type CREATE PUBLIC REPOSITORY AND PUSH to publish the files above"
if ($approval -cne 'CREATE PUBLIC REPOSITORY AND PUSH') {
    Write-Host 'Publication cancelled. No repository was created and no commit or push was made.'
    $global:LASTEXITCODE = 0
    return
}

$wasGitInitialized = $gitInitialized
if (-not $gitInitialized) {
    Invoke-Checked -Command 'git' -Arguments @('init', '--initial-branch', 'main') -FailureMessage 'Could not initialize Git.'
    $gitInitialized = $true
}
$branch = (& git branch --show-current).Trim()
if ($branch -ne 'main') {
    Invoke-Checked -Command 'git' -Arguments @('branch', '-M', 'main') -FailureMessage 'Could not set the main branch.'
}

$accountName = if ([string]::IsNullOrWhiteSpace([string]$account.name)) { $owner } else { [string]$account.name }
$noreplyAddress = "$($account.id)+$owner@users.noreply.github.com"
Invoke-Checked -Command 'git' -Arguments @('config', 'user.name', $accountName) -FailureMessage 'Could not set repository-local Git author name.'
Invoke-Checked -Command 'git' -Arguments @('config', 'user.email', $noreplyAddress) -FailureMessage 'Could not set repository-local Git no-reply address.'

if ($repoExists) {
    if (-not $originUrl) {
        Invoke-Checked -Command 'git' -Arguments @('remote', 'add', 'origin', $gitUrl) -FailureMessage 'Could not add the inspected repository as origin.'
    }
    Invoke-Checked -Command 'gh' -Arguments @('auth', 'setup-git') -FailureMessage 'Could not configure Git to use GitHub CLI authentication.'
    Invoke-Checked -Command 'git' -Arguments @('fetch', 'origin') -FailureMessage 'Could not fetch existing remote history.'
    if ($remoteHasHistory) {
        $defaultBranch = [string]$repoInfo.default_branch
        $ancestorArgs = @('merge-base', '--is-ancestor', "origin/$defaultBranch", 'HEAD')
        & git @ancestorArgs *> $null
        if ($LASTEXITCODE -ne 0) {
            throw 'Remote history is not an ancestor of the local branch. Refusing to overwrite or merge it automatically.'
        }
    }
}

Invoke-Checked -Command 'git' -Arguments @('add', '-A', '--', '.') -FailureMessage 'Could not stage project source.'
Write-Host ''
Write-Host 'Staged changes:'
& git status --short
& git diff --cached --stat
if ($LASTEXITCODE -ne 0) {
    throw 'Could not inspect staged changes.'
}
& git diff --cached --quiet
if ($LASTEXITCODE -eq 0) {
    Write-Host 'There are no new changes to commit.'
}
else {
    $message = if ($wasGitInitialized) { 'Update PANDA MIRROR' } else { 'Publish PANDA MIRROR source' }
    Invoke-Checked -Command 'git' -Arguments @('commit', '-m', $message, '-m', 'Co-authored-by: Copilot App <223556219+Copilot@users.noreply.github.com>') -FailureMessage 'Git commit failed.'
}

if (-not $repoExists) {
    Invoke-Checked -Command 'gh' -Arguments @('repo', 'create', $repositoryName, '--public', '--description', $description) -FailureMessage 'Could not create the public GitHub repository.'
    Invoke-Checked -Command 'git' -Arguments @('remote', 'add', 'origin', $gitUrl) -FailureMessage 'Repository exists, but adding origin failed.'
}
Invoke-Checked -Command 'gh' -Arguments @('auth', 'setup-git') -FailureMessage 'Could not configure Git to use GitHub CLI authentication.'
Invoke-Checked -Command 'git' -Arguments @('push', '--set-upstream', 'origin', 'main') -FailureMessage 'Push failed. No force-push was attempted.'

$publishedInfo = (& gh api "repos/$owner/$repositoryName" --jq '{html_url,visibility,default_branch}')
if ($LASTEXITCODE -ne 0) {
    throw 'Push completed, but GitHub repository verification failed.'
}
$published = $publishedInfo | ConvertFrom-Json
$remoteCommit = (& gh api "repos/$owner/$repositoryName/commits/main" --jq .sha)
if ($LASTEXITCODE -ne 0 -or $remoteCommit.Trim() -ne (& git rev-parse HEAD).Trim()) {
    throw 'GitHub main branch does not match the local commit after push.'
}
$remoteTree = @(& gh api "repos/$owner/$repositoryName/git/trees/$($remoteCommit.Trim())?recursive=1" --jq '.tree[] | select(.type == "blob") | .path')
if ($LASTEXITCODE -ne 0) {
    throw 'Push completed, but GitHub file-tree verification failed.'
}
$localTree = @(& git ls-tree -r --name-only HEAD)
if ($LASTEXITCODE -ne 0 -or (($remoteTree | Sort-Object) -join "`n") -ne (($localTree | Sort-Object) -join "`n")) {
    throw 'Push completed, but GitHub files do not match the committed local files.'
}
if ($published.visibility -ne 'public') {
    throw 'The repository exists but GitHub does not report it as public.'
}
Write-Host ''
Write-Host "Verified public repository: $($published.html_url)"
Write-Host "Published commit: $($remoteCommit.Trim())"
Write-Host 'GitHub Actions will build packages from version tags; no platform release is claimed before its workflow succeeds.'
