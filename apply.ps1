param(
    [string]$Target = "D:\kg_metabolism"
)

Write-Host "Copying plugins to $Target ..."
Copy-Item -Recurse -Force "$PSScriptRoot\drop-in\*" $Target

Push-Location $Target
try {
    python -m unittest discover -s tests
    $code = $LASTEXITCODE
} finally {
    Pop-Location
}
exit $code
