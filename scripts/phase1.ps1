[CmdletBinding()]
param(
    [ValidateSet('Setup', 'Verify', 'Data', 'Database', 'Benchmark')]
    [string]$Action = 'Verify'
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$bin = Join-Path $root '.venv-phase1/Scripts'
$python = Join-Path $bin 'python.exe'
$dvc = Join-Path $bin 'dvc.exe'

function Invoke-Checked {
    param([string]$Program, [string[]]$Arguments)

    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "$(Split-Path -Leaf $Program) $($Arguments -join ' ') exited with code $LASTEXITCODE."
    }
}

$previousPath = $env:Path
Push-Location -LiteralPath $root
try {
    if ($Action -eq 'Setup') {
        if (-not (Test-Path -LiteralPath $python)) {
            Invoke-Checked 'py.exe' @('-3.13', '-m', 'venv', '.venv-phase1')
        }
        Invoke-Checked $python @('-m', 'pip', 'install', '-r', 'requirements-phase1.txt')
    }
    if (-not (Test-Path -LiteralPath $python) -or -not (Test-Path -LiteralPath $dvc)) {
        throw 'The Phase 1 environment is missing or incomplete. Run scripts/phase1.ps1 Setup.'
    }
    # DVC stages use a bare python command. Give them this environment too.
    $env:Path = "$bin;$previousPath"

    switch ($Action) {
        'Data' {
            Invoke-Checked $python @('-m', 'corenex.ingestion', 'acquire')
            Invoke-Checked $dvc @('repro')
        }
        'Database' {
            if (-not $env:CORENEX_DATABASE_URL) {
                throw 'Set CORENEX_DATABASE_URL in this terminal to a designated CoreNex PostgreSQL database.'
            }
            if (-not (Test-Path -LiteralPath 'data/processed/release.json')) {
                throw 'The validated release is missing. Run scripts/phase1.ps1 Data first.'
            }
            Invoke-Checked $python @('-m', 'corenex.ingestion', 'migrate')
            Invoke-Checked $python @('-m', 'corenex.ingestion', 'load')
        }
        'Benchmark' {
            Invoke-Checked $python @('-m', 'corenex.ingestion', 'benchmark')
        }
        default {
            Invoke-Checked $python @('-m', 'pip', 'check')
            Invoke-Checked $dvc @('status')
            Invoke-Checked $python @('-m', 'pytest', '-q')
        }
    }
}
finally {
    $env:Path = $previousPath
    Pop-Location
}
