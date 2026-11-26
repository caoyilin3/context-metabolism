param(
    [string]$Profile = "desktop",
    [string]$DshBin = "C:\Users\dell\AppData\Roaming\npm\node_modules\@deepseek-ai\dsh\lib\bin.js"
)

$ErrorActionPreference = "Stop"
$here = $PSScriptRoot
$homeDir = Join-Path $env:USERPROFILE ".dsh"
$target = Join-Path $homeDir "profiles\$Profile\node_modules\dsh-plugin-context-metabolism"

Write-Host "Installing into $target ..."
New-Item -ItemType Directory -Force $target | Out-Null
Copy-Item -Recurse -Force (Join-Path $here "lib") (Join-Path $target "lib")
Copy-Item -Force (Join-Path $here "package.json") $target
Copy-Item -Force (Join-Path $here "cordis.patch.yml") $target

$patch = Join-Path $homeDir "cordis.patch.yml"
Copy-Item $patch "$patch.bak" -Force
$text = Get-Content $patch -Raw -Encoding utf8
if ($text -notmatch "dsh-plugin-context-metabolism") {
    $text += @"

- insert:
    - id: context-metabolism
      name: dsh-plugin-context-metabolism
      config:
        dataDir: ''
"@
    Set-Content -Path $patch -Value $text -Encoding utf8 -NoNewline
    Write-Host "Patch row appended."
} else {
    Write-Host "Patch row already present."
}

if (Test-Path $DshBin) {
    Write-Host "Composed config check (warnings from a mismatched global dsh are ignored):"
    $old = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    node $DshBin --profile $Profile --dump-config 2>$null |
        Select-String -Pattern "context-metabolism" -Context 0,2
    $ErrorActionPreference = $old
}

Write-Host "Restart DSH to activate the tools."
exit 0
