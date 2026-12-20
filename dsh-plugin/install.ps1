param(
    [string]$Profile = "desktop"
)

$ErrorActionPreference = "Stop"
$here = $PSScriptRoot
$dshHome = if ($env:DSH_HOME) { $env:DSH_HOME } else { Join-Path $env:USERPROFILE ".dsh" }
$profileDir = Join-Path $dshHome "profiles\$Profile"

if (-not (Test-Path (Join-Path $profileDir "package.json"))) {
    Write-Host "DSH profile '$Profile' not found at $profileDir"
    $profilesDir = Join-Path $dshHome "profiles"
    if (Test-Path $profilesDir) {
        $names = Get-ChildItem $profilesDir -Directory | Select-Object -ExpandProperty Name
        if ($names) { Write-Host "Available profiles: $($names -join ', ')" }
    }
    Write-Host "Start DSH once first, then retry with a valid -Profile."
    exit 1
}

$target = Join-Path $profileDir "node_modules\dsh-plugin-context-metabolism"
Write-Host "Installing into $target ..."
New-Item -ItemType Directory -Force (Join-Path $target "lib") | Out-Null
Copy-Item -Force (Join-Path $here "lib\*") (Join-Path $target "lib")
Copy-Item -Force (Join-Path $here "package.json") $target
Copy-Item -Force (Join-Path $here "cordis.patch.yml") $target

$homePatch = Join-Path $dshHome "cordis.patch.yml"
$hasHomeEntry = $false
if (Test-Path $homePatch) {
    $patchText = Get-Content $homePatch -Raw -Encoding UTF8
    if ($patchText -match "(?m)^\s*-\s*id:\s*context-metabolism\s*$") { $hasHomeEntry = $true }
}

if ($hasHomeEntry) {
    Write-Host "Found an existing context-metabolism entry in $homePatch; leaving it as-is."
} else {
    $pkgPath = Join-Path $profileDir "package.json"
    $pkg = Get-Content $pkgPath -Raw -Encoding UTF8 | ConvertFrom-Json
    if (-not $pkg.dsh -or -not $pkg.dsh.profile) {
        Write-Host "Unexpected profile package.json (missing dsh.profile)."
        exit 1
    }
    $bundles = @($pkg.dsh.profile.bundles)
    if ($bundles -contains "dsh-plugin-context-metabolism") {
        Write-Host "Bundle already registered in profile package.json."
    } else {
        Copy-Item $pkgPath "$pkgPath.bak-cm" -Force
        $pkg.dsh.profile.bundles = @($bundles + "dsh-plugin-context-metabolism")
        $json = $pkg | ConvertTo-Json -Depth 50
        [System.IO.File]::WriteAllText($pkgPath, $json, (New-Object System.Text.UTF8Encoding($false)))
        Write-Host "Registered bundle in profile package.json (backup: package.json.bak-cm)."
    }
}

Write-Host "Done. Fully quit and restart DSH to activate the context_* tools."
exit 0
