from pathlib import Path
from lab.core.csil import compile_dll, locate_compiler
from lab.core.schema import ProjectBundle, load_project

_ORDERED_FILES = (
    "fault_fsm/fault_fsm_table.h",
    "io/adc.h",
    "io/adc.c",
    "io/pwm.h",
    "io/pwm.c",
    "soft_start/soft_start.h",
    "soft_start/soft_start.c",
    "classifier/classifier.h",
    "classifier/classifier.c",
    "current_loop/current_loop.h",
    "current_loop/current_loop.c",
    "fault_fsm/fault_fsm.h",
    "fault_fsm/fault_fsm.c",
    "app/ocp_app.h",
    "app/ocp_app.c",
)


def amalgamate_for_simba(
    project_dir: Path,
    quantize: bool = False,
    parts: str = "ideal",
    init_state: int = 0,
    init_state_ticks: int = 0,
) -> str:
    bundle = load_project(project_dir)
    body = _concat_firmware(project_dir / "firmware")
    cfg_init = _format_config(bundle, quantize, parts)
    return "\n".join([
        '#include "simba_library.h"',
        "#include <stdlib.h>",
        "#include <math.h>",
        body,
        cfg_init,
        _simba_callbacks(init_state, init_state_ticks),
    ])


def write_and_verify_amalgamation(
    project_dir: Path,
    out_dir: Path,
    quantize: bool = False,
    parts: str = "ideal",
) -> tuple[Path, str]:
    out_dir.mkdir(parents=True, exist_ok=True)
    simba_c = amalgamate_for_simba(project_dir, quantize=quantize, parts=parts)
    out_path = out_dir / "ocp_amalgamated_simba.c"
    out_path.write_text(simba_c, encoding="utf-8")

    compiler = locate_compiler()
    if compiler is None:
        return out_path, "skipped gcc check: compiler not found"

    bundle = load_project(project_dir)
    body = _concat_firmware(project_dir / "firmware")
    cfg_init = _format_config(bundle, quantize, parts)
    host_src = "\n".join([
        "#include <stdlib.h>",
        "#include <math.h>",
        body,
        cfg_init,
        "OcpRegisters g_regs;",
        "void amalg_init(void) { ocp_init(&g_regs); }",
        "double amalg_step(double i_a, double vin_v, double vout_v) {",
        "    OcpInputs in_v = {i_a, vin_v, vout_v};",
        "    OcpOutputs out_v = ocp_step(&CFG, &g_regs, in_v);",
        "    return out_v.duty;",
        "}",
    ])
    host_c = out_dir / "ocp_amalgamated_host.c"
    host_c.write_text(host_src, encoding="utf-8")
    dll_path, err = compile_dll([], [], host_src, "amalg_check", out_dir, compiler)
    if dll_path is None:
        return out_path, "FAIL: " + err
    return out_path, "PASS"


def _concat_firmware(fw_dir: Path) -> str:
    chunks: list[str] = []
    for rel in _ORDERED_FILES:
        text = (fw_dir / rel).read_text(encoding="utf-8")
        kept: list[str] = []
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("#include "):
                continue
            kept.append(line)
        chunks.append("\n".join(kept))
    return "\n\n".join(chunks)


def _format_config(bundle: ProjectBundle, quantize: bool, parts: str) -> str:
    s = bundle.spec
    ts = 1.0 / s.control.control_hz
    vf_ff = 0.0
    req_ff = 0.0
    if parts != "ideal" and parts in bundle.components.profiles:
        prof = bundle.components.profiles[parts]
        vf_ff = 0.5 * (prof.diode_vf_25c_v + prof.diode_vf_70c_v)
        r_on = 0.5 * (prof.rds_on_25c_ohm + prof.rds_on_70c_ohm)
        r_d = 0.5 * (prof.diode_rd_25c_ohm + prof.diode_rd_70c_ohm)
        req_ff = prof.l_dcr_25c_ohm + prof.r_shunt_ohm + 0.5 * r_on + 0.5 * r_d

    fields = [
        f"{s.protection.trip_current_a:.12g}",
        f"{s.protection.release_current_a:.12g}",
        f"{s.protection.class_one_current_a:.12g}",
        f"{s.protection.class_two_current_a:.12g}",
        f"{s.protection.class_voltage_floor_v:.12g}",
        f"{s.output.soft_start_s:.12g}",
        f"{s.output.max_duty:.12g}",
        f"{ts:.12g}",
        f"{s.power_stage.c_out_f:.12g}",
        f"{s.control.tuning.kp:.12g}",
        f"{s.control.tuning.ki:.12g}",
        f"{s.control.tuning.vout_ff_lead:.12g}",
        f"{s.control.tuning.vout_ff_dv_clamp_v:.12g}",
        f"{s.control.tuning.adc_desat_current_a:.12g}",
        f"{s.control.tuning.integ_duty_min:.12g}",
        f"{s.control.tuning.integ_duty_max:.12g}",
        f"{vf_ff:.12g}",
        f"{req_ff:.12g}",
        f"{s.input.nom_v:.12g}",
        f"{s.input.min_v:.12g}",
        "1" if quantize else "0",
        str(int(s.control.adc_bits)),
        f"{s.control.adc_current_fs_a:.12g}",
        f"{s.control.adc_voltage_fs_v:.12g}",
        str(int(s.control.dpwm_bits)),
    ]
    return "static const OcpConfig CFG = {\n    " + ",\n    ".join(fields) + "\n};"


def _simba_callbacks(init_state: int = 0, init_state_ticks: int = 0) -> str:
    extra_init = ""
    if init_state != 0 or init_state_ticks != 0:
        extra_init = (
            f"\n    data.regs.fsm.state = {int(init_state)};"
            f"\n    data.regs.fsm.state_ticks = {int(init_state_ticks)};"
            "\n    data.regs.primed = 1;"
        )
    return """
typedef struct {
    OcpRegisters regs;
} model_data;

model_data data;

void initialize() {
    ocp_init(&data.regs);""" + extra_init + """
}

void calculate_outputs(double* outputs, double* inputs, double time, double time_step) {
    OcpInputs in_vals;
    OcpOutputs out_vals;
    (void)time;
    (void)time_step;
    in_vals.i_meas_a = inputs[0];
    in_vals.vin_meas_v = inputs[1];
    in_vals.vout_meas_v = inputs[2];
    out_vals = ocp_step(&CFG, &data.regs, in_vals);
    outputs[0] = out_vals.duty;
    outputs[1] = out_vals.enable;
    outputs[2] = (double)out_vals.state;
    outputs[3] = (double)out_vals.fault_class;
    outputs[4] = out_vals.iref_a;
    outputs[5] = out_vals.i_att_a;
}

void terminate() {
}

double next_discontinuity_event(double time, double time_step) {
    (void)time;
    (void)time_step;
    return SIMBA_EVENT_TIME_UNDEFINED;
}

void* snapshot(snapshot_mode mode, void* snapshot_ptr) {
    model_data* model_data_ptr;
    switch (mode) {
        case SNAPSHOT_CREATE:
            model_data_ptr = (model_data*)malloc(sizeof(model_data));
            if (model_data_ptr == 0) {
                return 0;
            }
            *model_data_ptr = data;
            return (void*)model_data_ptr;
        case SNAPSHOT_UPDATE:
            model_data_ptr = (model_data*)snapshot_ptr;
            *model_data_ptr = data;
            return snapshot_ptr;
        case SNAPSHOT_LOAD:
            model_data_ptr = (model_data*)snapshot_ptr;
            data = *model_data_ptr;
            return snapshot_ptr;
        case SNAPSHOT_DELETE:
            free(snapshot_ptr);
            return 0;
    }
    return 0;
}
""".strip()
