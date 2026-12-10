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
$Suites = @(
    "open_loop",
    "smoke",
    "nonideal_smoke",
    "dvt",
    "stress_detailed",
    "complete_mission_profile",
    "temperature_effects",
    "integrated_p1"
)

foreach ($suite in $Suites) {
    if ($suite -eq "complete_mission_profile") {
        $OutDir = "projects\dc_ups_sscb\simba_gui\complete_mission_profile\int_complete_mission_profile_thermal"
    } else {
        $OutDir = "projects\dc_ups_sscb\simba_gui\$suite"
    }
    Write-Host "`n[Export] dc_ups_sscb :: $suite -> $OutDir" -ForegroundColor Yellow
    .\psim export dc_ups_sscb --suite $suite --out $OutDir --lib-out $LibOut
    if ($LASTEXITCODE -ne 0) {
        Write-Error "Export failed for suite $suite (exit $LASTEXITCODE)"
        exit $LASTEXITCODE
    }
}

$LmLib = Join-Path $LibOut "lm51770.jsimbalib"
if (Test-Path $LmLib) {
    Copy-Item -Force $LmLib (Join-Path $LibOut "PowerICs_4SBB.jsimbalib")
}

$PreviewMap = @{
    "open_loop_ol_boost_pass.svg" = "projects\dc_ups_sscb\simba_gui\open_loop\ol_boost_pass\schematic.svg"
    "smoke_s1_passthrough_charge.svg" = "projects\dc_ups_sscb\simba_gui\smoke\s1_passthrough_charge\schematic.svg"
    "smoke_s7_compound_mains_drop_short.svg" = "projects\dc_ups_sscb\simba_gui\smoke\s7_compound_mains_drop_short\schematic.svg"
    "nonideal_smoke_ni_compound_mains_drop_short_mcu.svg" = "projects\dc_ups_sscb\simba_gui\nonideal_smoke\ni_compound_mains_drop_short_mcu\schematic.svg"
    "stress_detailed_sd_bolted_short_18v_bat.svg" = "projects\dc_ups_sscb\simba_gui\stress_detailed\sd_bolted_short_18v_bat\schematic.svg"
    "complete_mission_profile_int_complete_mission_profile_thermal.svg" = "projects\dc_ups_sscb\simba_gui\complete_mission_profile\int_complete_mission_profile_thermal\schematic.svg"
    "temperature_effects_temp_minus40c.svg" = "projects\dc_ups_sscb\simba_gui\temperature_effects\temp_minus40c\schematic.svg"
    "temperature_effects_temp_85c.svg" = "projects\dc_ups_sscb\simba_gui\temperature_effects\temp_85c\schematic.svg"
    "integrated_p1_int_multi_fault_ladder_50a_85a_145a_short_mains.svg" = "projects\dc_ups_sscb\simba_gui\integrated_p1\int_multi_fault_ladder_50a_85a_145a_short_mains\schematic.svg"
    "integrated_p1_int_mains_brownout_sag_iec61000_4_29.svg" = "projects\dc_ups_sscb\simba_gui\integrated_p1\int_mains_brownout_sag_iec61000_4_29\schematic.svg"
}
New-Item -ItemType Directory -Force -Path "projects\dc_ups_sscb\simba_gui\schematics" | Out-Null
foreach ($entry in $PreviewMap.GetEnumerator()) {
    if (Test-Path $entry.Value) {
        Copy-Item -Force $entry.Value (Join-Path "projects\dc_ups_sscb\simba_gui\schematics" $entry.Key)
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
