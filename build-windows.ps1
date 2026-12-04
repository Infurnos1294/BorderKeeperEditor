param([string]$Python = 'python')

$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath $PSScriptRoot
try {
    & $Python -m PyInstaller --noconfirm --clean --onefile --windowed `
        --name BorderKeeperEditor --distpath dist --workpath build --specpath build `
        --add-data "${PSScriptRoot}\catalog.json:." `
        --add-data "${PSScriptRoot}\en.json:." `
        --add-data "${PSScriptRoot}\PreviewBridge.cs:." `
        (Join-Path $PSScriptRoot 'editor.pyw')
    if ($LASTEXITCODE -ne 0) {
        throw "PyInstaller failed with exit code $LASTEXITCODE."
    }
}
finally {
    Pop-Location
}
