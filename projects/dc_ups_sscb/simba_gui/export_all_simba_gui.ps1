param(
    [switch]$RunDvt,
    [switch]$SkipVerify
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..\..")).Path
Set-Location $RepoRoot

Write-Host "=== dc_ups_sscb SIMBA Desktop GUI Export & Verification ===" -ForegroundColor Cyan

$licCheck = uv run python -c "import aesim.simba as s; ok = bool(s.License.IsLicenseValid(True)); print('VALID' if ok else 'INVALID:' + str(s.License.errorCode) + ':' + str(s.License.GetLicenseStatusString()))"
if ($licCheck -notmatch "^VALID") {
    Write-Error "SIMBA license is not valid ($licCheck). Renew/activate SIMBA_DEPLOYMENT_KEY in SIMBA Desktop or your environment, then re-run this script."
    exit 1
}

$LibOut = "projects\dc_ups_sscb\simba_gui\libs"
$Suites = @("open_loop", "smoke", "nonideal_smoke", "dvt", "stress_detailed")

foreach ($suite in $Suites) {
    $OutDir = "projects\dc_ups_sscb\simba_gui\$suite"
    Write-Host "`n[Export] dc_ups_sscb :: $suite -> $OutDir" -ForegroundColor Yellow
    .\psim export dc_ups_sscb --suite $suite --out $OutDir --lib-out $LibOut
    if ($LASTEXITCODE -ne 0) {
        Write-Error "Export failed for suite $suite (exit $LASTEXITCODE)"
        exit $LASTEXITCODE
    }
}

if (-not $SkipVerify) {
    Write-Host "`n[Verify] Loading all exported .jsimba projects with aesim.simba.JsonProjectRepository..." -ForegroundColor Yellow
    uv run python -c "from pathlib import Path; import aesim.simba as s; files = sorted(Path('projects/dc_ups_sscb/simba_gui').rglob('*.jsimba')); assert files, 'No .jsimba files found'; [print('  OK:', f, 'designs=', len(list(s.JsonProjectRepository(str(f)).GetDesigns()))) for f in files]; print('TOTAL_VERIFIED:', len(files))"
    if ($LASTEXITCODE -ne 0) {
        Write-Error "SIMBA .jsimba load verification failed."
        exit $LASTEXITCODE
    }
}

if ($RunDvt) {
    Write-Host "`n[Run] Executing full 16-scenario dc_ups_sscb DVT suite (max_workers=2)..." -ForegroundColor Yellow
    .\psim run dc_ups_sscb --suite dvt --no-cache --export-jsimba
    if ($LASTEXITCODE -ne 0) {
        Write-Error "DVT suite execution failed (exit $LASTEXITCODE)"
        exit $LASTEXITCODE
    }
    Write-Host "`n[Report] Refreshing dc_ups_sscb Stages 0-7 dossier..." -ForegroundColor Yellow
    .\psim report dc_ups_sscb
}

Write-Host "`nDone! Open any design.jsimba under projects\dc_ups_sscb\simba_gui\ in SIMBA Desktop GUI." -ForegroundColor Green
