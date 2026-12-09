$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..\..")).Path
Push-Location $RepoRoot
try {
    Write-Host "Checking SIMBA license status..." -ForegroundColor Cyan
    uv run python -c "import aesim.simba as s; ok = s.License.IsLicenseValid(True); print('SIMBA License Valid:', ok, '| Status:', s.License.GetLicenseStatusString(), '| Parallel Seats:', s.License.NumberOfAvailableParallelSimulationLicense()); raise SystemExit(0 if ok else 1)"
    if ($LASTEXITCODE -ne 0) {
        Write-Error "SIMBA license is currently invalid/expired on this machine. Renew or activate your SIMBA license in SIMBA Desktop or .env (SIMBA_DEPLOYMENT_KEY) and re-run this script."
        exit 1
    }

    $Suites = @("open_loop", "smoke", "nonideal_smoke", "charge_discharge_nonideal", "lm51770_core", "lm51770_full")
    $LibOut = "projects\lm51770_4sbb\simba_gui\libs"

    foreach ($Suite in $Suites) {
        $OutDir = "projects\lm51770_4sbb\simba_gui\$Suite"
        Write-Host "Exporting suite '$Suite' -> $OutDir ..." -ForegroundColor Green
        .\psim export lm51770_4sbb --suite $Suite --out $OutDir --lib-out $LibOut
        if ($LASTEXITCODE -ne 0) {
            Write-Error "Export failed for suite $Suite"
            exit $LASTEXITCODE
        }
    }

    Write-Host "Validating exported .jsimba files with aesim.simba.JsonProjectRepository..." -ForegroundColor Cyan
    uv run python -c "from pathlib import Path; import aesim.simba as s; files = sorted(Path('projects/lm51770_4sbb/simba_gui').rglob('design.jsimba')); assert files, 'No design.jsimba found'; [print('VERIFIED:', f, 'designs=', len(list(s.JsonProjectRepository(str(f)).GetDesigns()))) for f in files]"
    if ($LASTEXITCODE -ne 0) {
        Write-Error "Validation of exported .jsimba files failed."
        exit $LASTEXITCODE
    }

    Write-Host "All 6 lm51770_4sbb suites exported and verified for SIMBA Desktop GUI!" -ForegroundColor Green
}
finally {
    Pop-Location
}
