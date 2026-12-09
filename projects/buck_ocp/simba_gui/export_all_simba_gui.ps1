$ErrorActionPreference = "Stop"

$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..\..")
Push-Location $RepoRoot
try {
    Write-Host "=== Buck OCP SIMBA Desktop GUI Exporter ===" -ForegroundColor Cyan
    Write-Host "Checking SIMBA license status..."
    uv run python -c "from powersim.backends.simba import _get_simba_module; s = _get_simba_module(); ok = bool(s.License.IsLicenseValid(False)); print('SIMBA License Valid:', ok, '| Status:', s.License.GetLicenseStatusString()); raise SystemExit(0 if ok else 2)"
    if ($LASTEXITCODE -ne 0) {
        Write-Host ""
        Write-Host "[BLOCKED] SIMBA license is currently invalid/expired (errorCode=118)." -ForegroundColor Red
        Write-Host "Please refresh your SIMBA Desktop license or update SIMBA_DEPLOYMENT_KEY / SIMBA_LICENSE_V6 in .env, then re-run:" -ForegroundColor Yellow
        Write-Host "  powershell -ExecutionPolicy Bypass -File .\projects\buck_ocp\simba_gui\export_all_simba_gui.ps1" -ForegroundColor Yellow
        exit 2
    }

    $Exports = @(
        @{ Suite = "open_loop";          Scenario = "pass_through_24v";            Out = "projects\buck_ocp\simba_gui\01_open_loop\pass_through_24v" },
        @{ Suite = "open_loop";          Scenario = "half_duty_24v";               Out = "projects\buck_ocp\simba_gui\01_open_loop\half_duty_24v" },
        @{ Suite = "open_loop";          Scenario = "overload_40a_open_loop";      Out = "projects\buck_ocp\simba_gui\01_open_loop\overload_40a_open_loop" },
        @{ Suite = "smoke";              Scenario = "normal_20a_closed";           Out = "projects\buck_ocp\simba_gui\02_smoke_digital_c99\normal_20a_closed" },
        @{ Suite = "smoke";              Scenario = "short_24v_smoke";             Out = "projects\buck_ocp\simba_gui\02_smoke_digital_c99\short_24v_smoke" },
        @{ Suite = "classification";     Scenario = "overload_40a_class";          Out = "projects\buck_ocp\simba_gui\03_classification_real\overload_40a_class" },
        @{ Suite = "classification";     Scenario = "overload_80a_class";          Out = "projects\buck_ocp\simba_gui\03_classification_real\overload_80a_class" },
        @{ Suite = "classification";     Scenario = "short_circuit_class";         Out = "projects\buck_ocp\simba_gui\03_classification_real\short_circuit_class" },
        @{ Suite = "final_validation";   Scenario = "short_24v";                   Out = "projects\buck_ocp\simba_gui\04_final_validation_macro\short_24v" },
        @{ Suite = "sil_mcu_validation"; Scenario = "short_24v";                   Out = "projects\buck_ocp\simba_gui\05_sil_mcu_quantized\short_24v" },
        @{ Suite = "stress";             Scenario = "short_30v_stress";            Out = "projects\buck_ocp\simba_gui\06_stress_real_estimate\short_30v_stress" },
        @{ Suite = "stress_detailed";    Scenario = "short_30v_stress_detailed";   Out = "projects\buck_ocp\simba_gui\07_stress_detailed_semi\short_30v_stress_detailed" },
        @{ Suite = "stress_detailed";       Scenario = "short_30v_schottky_detailed";  Out = "projects\buck_ocp\simba_gui\07_stress_detailed_semi\short_30v_schottky_detailed" },
        @{ Suite = "recovery";              Scenario = "clear_during_off_recovers";    Out = "projects\buck_ocp\simba_gui\08_recovery\clear_during_off_recovers" },
        @{ Suite = "complete_nonideal_ocp"; Scenario = "multi_fault_active_24v";       Out = "projects\buck_ocp\simba_gui\09_complete_nonideal_ocp\multi_fault_active_24v" },
        @{ Suite = "complete_nonideal_ocp"; Scenario = "multi_fault_60s_recovery_24v"; Out = "projects\buck_ocp\simba_gui\09_complete_nonideal_ocp\multi_fault_60s_recovery_24v" }
    )

    foreach ($Item in $Exports) {
        Write-Host ("Exporting suite={0} scenario={1} -> {2}" -f $Item.Suite, $Item.Scenario, $Item.Out) -ForegroundColor Green
        .\psim export buck_ocp --suite $Item.Suite --scenario $Item.Scenario --out $Item.Out
        if ($LASTEXITCODE -ne 0) {
            throw ("Export failed for {0}/{1} with exit code {2}" -f $Item.Suite, $Item.Scenario, $LASTEXITCODE)
        }
    }

    Write-Host ""
    Write-Host "Verifying every exported design.jsimba via aesim.simba.JsonProjectRepository..." -ForegroundColor Cyan
    uv run python -c "from pathlib import Path; from powersim.backends.simba import _get_simba_module; s = _get_simba_module(); files = sorted(Path('projects/buck_ocp/simba_gui').rglob('design.jsimba')); assert len(files) >= 16, f'Expected >=16 files, got {len(files)}'; [print(f'OK: {f} | designs={len(list(s.JsonProjectRepository(str(f)).GetDesigns()))} | devs={len(list(list(s.JsonProjectRepository(str(f)).GetDesigns())[0].Circuit.Devices))}') for f in files]"
    if ($LASTEXITCODE -ne 0) {
        throw "Verification of exported .jsimba files failed."
    }

    Write-Host ""
    Write-Host "All 16 Buck OCP SIMBA Desktop GUI projects exported and verified!" -ForegroundColor Green
}
finally {
    Pop-Location
}
