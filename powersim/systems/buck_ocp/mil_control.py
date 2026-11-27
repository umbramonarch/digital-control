from __future__ import annotations

from typing import Any

from powersim.core.blueprint import DeviceSpec, NetSpec, SignalBinding, endpoint
from powersim.systems.buck_ocp.power_stage import fmt


def expression_device(key: str, inputs: int, expression: str, sampling_time: float, position: tuple[float, float]) -> DeviceSpec:
    return DeviceSpec(key, "user_defined_expression", {
        "NumberOfInputs": inputs,
        "Expression": expression,
        "SamplingTime": sampling_time,
    }, position=position)


def memory_device(key: str, initial: float, sampling_time: float, position: tuple[float, float]) -> DeviceSpec:
    return DeviceSpec(key, "memory", {
        "InitialValue": initial,
        "SamplingTime": sampling_time,
    }, position=position)


def closed_loop_control(
    system: dict[str, Any],
    profile: dict[str, Any],
    values: dict[str, Any],
    include_stress_signals: bool = False,
) -> tuple[list[DeviceSpec], list[NetSpec], tuple[SignalBinding, ...]]:
    control = system["control"]
    electrical = system["electrical"]
    protection = system["protection"]
    tuning = control["tuning"]
    ts = 1.0 / float(electrical["control_update_frequency_hz"])
    fsw = float(electrical["switching_frequency_hz"])
    sampling_zero = control["continuous_sampling_time"]
    trip = protection["trip_current_a"]
    release = protection["release_current_a"]
    class1_a = float(protection["classification_class_one_current_a"])
    class2_a = float(protection["classification_class_two_current_a"])
    v_floor = float(protection["classification_voltage_floor_v"])
    cout = float(profile["output_capacitance_f"])
    tdet = protection["detection_window_s"]
    tdet_eval = max(tdet - ts, 0.0)
    tph1 = protection["phase_one_duration_s"]
    tph2 = protection["phase_two_duration_s"]
    tph3 = protection["phase_three_duration_s"]
    iref1 = protection["phase_one_current_a"]
    iref2 = protection["phase_two_current_a"]
    iref3 = protection["phase_three_current_a"]
    trec = protection["recovery_release_time_s"]
    toff = protection["recovery_off_duration_s"]
    tss = protection["soft_start_duration_s"]
    dmax = protection["maximum_duty"]
    kp = tuning["proportional_gain"]
    ki = tuning["integral_gain"]
    vin_nom = electrical["nominal_input_voltage_v"]
    vin_min = electrical["minimum_input_voltage_v"]
    duty_eps = control["duty_saturation_tolerance"]
    oc_on = protection["hardware_comparator_on_current_a"]
    oc_release = protection["hardware_comparator_release_current_a"]
    oc_center = (oc_on + oc_release) / 2.0
    oc_width = oc_on - oc_release
    total1 = tph1 + tph2 + tph3
    total2 = tdet + tph2 + tph3
    total3 = tdet + tph3
    devices = [
        DeviceSpec("AVG_iL", "average", {"Frequency": fsw, "Initial": values["initial_inductor_a"], "SamplingTime": sampling_zero}, position=(0, 108)),
        DeviceSpec("AVG_vin", "average", {"Frequency": fsw, "Initial": values["vin"], "SamplingTime": sampling_zero}, position=(0, 122)),
        DeviceSpec("AVG_vout", "average", {"Frequency": fsw, "Initial": values["initial_output_v"], "SamplingTime": sampling_zero}, position=(0, 136)),
        DeviceSpec("ZOH_iL", "zero_order_hold", {"SamplingTime": ts}, position=(24, 108)),
        DeviceSpec("ZOH_vin", "zero_order_hold", {"SamplingTime": ts}, position=(24, 122)),
        DeviceSpec("ZOH_vout", "zero_order_hold", {"SamplingTime": ts}, position=(24, 136)),
        memory_device("M_iL_prev", values["initial_inductor_a"], ts, (48, 108)),
        memory_device("M_vin_prev", values["vin"], ts, (48, 122)),
        memory_device("M_vout_prev", values["initial_output_v"], ts, (48, 136)),
        expression_device(
            "X_iatt",
            6,
            "0.5*(i3+i4)*max(0.5*(i1+i2)-" + fmt(cout / ts) + "*(i5-i6),0)/max(0.5*(i5+i6)," + fmt(v_floor) + ")",
            ts,
            (72, 114),
        ),
        expression_device("X_class_meas", 1, "if(i1>=" + fmt(class1_a) + ",1,if(i1>=" + fmt(class2_a) + ",2,3))", ts, (96, 120)),
        DeviceSpec("SCOPE_iatt", "control_scope", {"SamplingTime": ts}, position=(96, 108)),
        DeviceSpec("SCOPE_iL", "control_scope", {"SamplingTime": ts}, position=(48, 154)),
        DeviceSpec("SCOPE_vin", "control_scope", {"SamplingTime": ts}, position=(48, 166)),
        DeviceSpec("SCOPE_vout", "control_scope", {"SamplingTime": ts}, position=(48, 178)),
        memory_device("M_state", 0.0, ts, (120, 108)),
        memory_device("M_phase", 0.0, ts, (120, 122)),
        memory_device("M_class", 0.0, ts, (120, 136)),
        memory_device("M_trip_t", 0.0, ts, (120, 150)),
        memory_device("M_state_t", 0.0, ts, (120, 164)),
        memory_device("M_rec_t", 0.0, ts, (120, 178)),
        expression_device("X_trip", 1, "i1>=" + fmt(trip), ts, (144, 108)),
        expression_device("X_fresh", 2, "((i1==0)+(i1==6))*i2", ts, (172, 108)),
        expression_device("X_active", 1, "((i1==1)+(i1==2)+(i1==3)+(i1==5))", ts, (144, 122)),
        expression_device("X_limiting", 1, "((i1==1)+(i1==2)+(i1==3))", ts, (172, 122)),
        expression_device("X_classify_now", 3, "(i1==1)*(i2==0)*(i3>=" + fmt(tdet_eval) + ")", ts, (144, 136)),
        expression_device("X_class_next", 4, "if(i4>0,0,if(i2>0,i3,i1))", ts, (172, 136)),
        expression_device("X_class_eff", 3, "if(i2>0,i3,i1)", ts, (172, 154)),
        expression_device("X_phase_calc", 4,
            "if(i3>0,"
            "if(i2==1,if(i1>=" + fmt(total1) + ",4,if(i1<" + fmt(tph1) + ",1,if(i1<" + fmt(tph1 + tph2) + ",2,3))),"
            "if(i2==2,if(i1>=" + fmt(total2) + ",4,if(i1<" + fmt(tdet) + ",1,if(i1<" + fmt(tdet + tph2) + ",2,3))),"
            "if(i2==3,if(i1>=" + fmt(total3) + ",4,if(i1<" + fmt(tdet) + ",1,3)),1))),"
            "if(i4==4,4,0))", ts, (200, 144)),
        expression_device("X_state_next", 11,
            "if(i5>0,1,"
            "if(i1==4,if(i9>=" + fmt(toff) + ",6,4),"
            "if(i1==6,if(i4>0,1,if(i9>=" + fmt(tss) + ",0,6)),"
            "if(i6>0,if(i2==4,4,"
            "if(i1==5,if(i4>0,i2,5),"
            "if((i7>0)*(i8>=" + fmt(trec) + "),5,"
            "if(i11>0,if(i3==1,1,if(i3==2,2,3)),i2)))),i1))))", ts, (200, 108)),
        expression_device("X_trip_t_next", 3, "if(i1>0,0,if(i2>0,i3+" + fmt(ts) + ",i3))", ts, (144, 150)),
        expression_device("X_state_t_next", 3, "if(i1==i2,i3+" + fmt(ts) + ",0)", ts, (144, 166)),
        expression_device("X_rec_t_next", 4, "if(i1>0,if((i2>=" + fmt(dmax - duty_eps) + ")*(i3<" + fmt(release) + "),i4+" + fmt(ts) + ",0),0)", ts, (144, 182)),
        expression_device("X_iref", 2, "if((i2==1)+(i2==2)+(i2==3)+(i2==5),if(i1==1," + fmt(iref1) + ",if(i1==2," + fmt(iref2) + "," + fmt(iref3) + "))," + fmt(iref3) + ")", ts, (228, 108)),
        expression_device("X_enable", 1, "if(i1==4,0,1)", ts, (228, 122)),
        DeviceSpec("SCOPE_state", "control_scope", {"SamplingTime": ts}, position=(228, 136)),
        DeviceSpec("SCOPE_phase", "control_scope", {"SamplingTime": ts}, position=(228, 148)),
        DeviceSpec("SCOPE_iref", "control_scope", {"SamplingTime": ts}, position=(228, 160)),
        DeviceSpec("SCOPE_enable", "control_scope", {"SamplingTime": ts}, position=(228, 172)),
        expression_device("X_error", 2, "i1-i2", ts, (0, 220)),
        expression_device("X_ff", 2, "i1/max(i2," + fmt(vin_min) + ")", ts, (0, 234)),
        memory_device("M_integ", 0.0, ts, (24, 250)),
        expression_device("X_unsat", 4, "i1+(" + fmt(kp) + "*i2+" + fmt(ki) + "*i3)*" + fmt(vin_nom) + "/max(i4," + fmt(vin_min) + ")", ts, (24, 220)),
        expression_device("X_freeze", 2, "((i1>" + fmt(dmax) + ")*(i2>0))+((i1<0)*(i2<0))", ts, (48, 250)),
        expression_device("X_integ_next", 4, "if(i4>0,if(i3>0,i1,i1+i2*" + fmt(ts) + "),0)", ts, (72, 248)),
        expression_device("X_pi_clamped", 1, "min(max(i1,0)," + fmt(dmax) + ")", ts, (48, 220)),
        expression_device("X_softduty", 1, "min(" + fmt(dmax) + "," + fmt(dmax) + "*i1/" + fmt(tss) + ")", ts, (48, 234)),
        expression_device("X_duty_target", 3, "if(i1==4,0,if(i1==6,i3,if((i1==1)+(i1==2)+(i1==3),i2,1)))", ts, (72, 220)),
        memory_device("M_duty", 1.0, ts, (96, 220)),
        DeviceSpec("SCOPE_duty", "control_scope", {"SamplingTime": ts}, position=(96, 208)),
        DeviceSpec("K_PWM_FREQ", "constant", {"Value": fsw, "SamplingTime": sampling_zero}, position=(120, 210)),
        DeviceSpec("K_PWM_PHASE", "constant", {"Value": control["pwm_carrier_phase_shift"], "SamplingTime": sampling_zero}, position=(120, 224)),
        DeviceSpec("PWM_gen", "controlled_pwm_generator", {"SamplingTime": sampling_zero}, position=(144, 210)),
        DeviceSpec("AND_pwm_enable", "and_gate", {"SamplingTime": sampling_zero}, position=(172, 210)),
        DeviceSpec("K_OC", "constant", {"Value": oc_center, "SamplingTime": sampling_zero}, position=(120, 248)),
        DeviceSpec("CMP_oc", "hysteresis_comparator", {"Hysteresis": oc_width, "SamplingTime": sampling_zero}, position=(144, 248)),
        DeviceSpec("NOT_oc", "not_gate", {"SamplingTime": sampling_zero}, position=(172, 248)),
        DeviceSpec("AND_gate_oc", "and_gate", {"SamplingTime": sampling_zero}, position=(200, 220)),
        DeviceSpec("SCOPE_gate", "control_scope", {"SamplingTime": sampling_zero}, position=(228, 220)),
    ]
    if include_stress_signals:
        devices.extend([
            DeviceSpec("SCOPE_raw_iL", "control_scope", {"SamplingTime": sampling_zero}, position=(24, 188)),
            DeviceSpec("SCOPE_oc_trip", "control_scope", {"SamplingTime": sampling_zero}, position=(172, 262)),
            DeviceSpec("SCOPE_oc_release", "control_scope", {"SamplingTime": sampling_zero}, position=(200, 248)),
        ])
    gate_dynamics = bool(profile.get("include_gate_drive_dynamics", False))
    if gate_dynamics:
        devices.append(DeviceSpec("GATE_DRIVE", "first_order_transfer_function", {"K": 1.0, "Tau": profile["gate_drive_time_constant_s"], "SamplingTime": sampling_zero}, position=(228, 234)))
    nets = [
        NetSpec("raw_current", (endpoint("I_probe", "Out"), endpoint("AVG_iL", "In"), endpoint("CMP_oc", "In1")) + ((endpoint("SCOPE_raw_iL", "In"),) if include_stress_signals else ())),
        NetSpec("raw_vin", (endpoint("VP_in", "Out"), endpoint("AVG_vin", "In"))),
        NetSpec("raw_vout", (endpoint("VP_out", "Out"), endpoint("AVG_vout", "In"))),
        NetSpec("avg_current", (endpoint("AVG_iL", "Out"), endpoint("ZOH_iL", "In"))),
        NetSpec("avg_vin", (endpoint("AVG_vin", "Out"), endpoint("ZOH_vin", "In"))),
        NetSpec("avg_vout", (endpoint("AVG_vout", "Out"), endpoint("ZOH_vout", "In"))),
        NetSpec("sampled_current", (endpoint("ZOH_iL", "Out"), endpoint("M_iL_prev", "In"), endpoint("X_iatt", "i1"), endpoint("X_trip", "i1"), endpoint("X_error", "i2"), endpoint("X_rec_t_next", "i3"), endpoint("SCOPE_iL", "In"))),
        NetSpec("sampled_vin", (endpoint("ZOH_vin", "Out"), endpoint("M_vin_prev", "In"), endpoint("X_iatt", "i3"), endpoint("X_ff", "i2"), endpoint("X_unsat", "i4"), endpoint("SCOPE_vin", "In"))),
        NetSpec("sampled_vout", (endpoint("ZOH_vout", "Out"), endpoint("M_vout_prev", "In"), endpoint("X_iatt", "i5"), endpoint("X_ff", "i1"), endpoint("SCOPE_vout", "In"))),
        NetSpec("prev_current", (endpoint("M_iL_prev", "Out"), endpoint("X_iatt", "i2"))),
        NetSpec("prev_vin", (endpoint("M_vin_prev", "Out"), endpoint("X_iatt", "i4"))),
        NetSpec("prev_vout", (endpoint("M_vout_prev", "Out"), endpoint("X_iatt", "i6"))),
        NetSpec("attainable_current", (endpoint("X_iatt", "Out"), endpoint("X_class_meas", "i1"), endpoint("SCOPE_iatt", "In"))),
        NetSpec("state_memory", (endpoint("M_state", "Out"), endpoint("X_fresh", "i1"), endpoint("X_active", "i1"), endpoint("X_limiting", "i1"), endpoint("X_state_next", "i1"), endpoint("X_state_t_next", "i1"), endpoint("X_duty_target", "i1"), endpoint("X_enable", "i1"), endpoint("X_phase_calc", "i4"), endpoint("X_classify_now", "i1"), endpoint("X_iref", "i2"), endpoint("SCOPE_state", "In"))),
        NetSpec("phase_memory", (endpoint("M_phase", "Out"), endpoint("X_iref", "i1"), endpoint("SCOPE_phase", "In"))),
        NetSpec("class_memory", (endpoint("M_class", "Out"), endpoint("X_classify_now", "i2"), endpoint("X_class_next", "i1"), endpoint("X_class_eff", "i1"))),
        NetSpec("trip_timer_memory", (endpoint("M_trip_t", "Out"), endpoint("X_phase_calc", "i1"), endpoint("X_trip_t_next", "i3"), endpoint("X_state_next", "i10"))),
        NetSpec("state_timer_memory", (endpoint("M_state_t", "Out"), endpoint("X_classify_now", "i3"), endpoint("X_state_next", "i9"), endpoint("X_state_t_next", "i3"), endpoint("X_softduty", "i1"))),
        NetSpec("recovery_timer_memory", (endpoint("M_rec_t", "Out"), endpoint("X_state_next", "i8"), endpoint("X_rec_t_next", "i4"))),
        NetSpec("integrator_memory", (endpoint("M_integ", "Out"), endpoint("X_unsat", "i3"), endpoint("X_integ_next", "i1"))),
        NetSpec("duty_memory", (endpoint("M_duty", "Out"), endpoint("X_rec_t_next", "i2"), endpoint("PWM_gen", "DutyCycle"), endpoint("SCOPE_duty", "In"))),
        NetSpec("trip_condition", (endpoint("X_trip", "Out"), endpoint("X_fresh", "i2"), endpoint("X_state_next", "i4"))),
        NetSpec("fresh_trip", (endpoint("X_fresh", "Out"), endpoint("X_class_next", "i4"), endpoint("X_trip_t_next", "i1"), endpoint("X_state_next", "i5"))),
        NetSpec("active_state", (endpoint("X_active", "Out"), endpoint("X_phase_calc", "i3"), endpoint("X_trip_t_next", "i2"), endpoint("X_state_next", "i6"))),
        NetSpec("limiting_state", (endpoint("X_limiting", "Out"), endpoint("X_state_next", "i7"), endpoint("X_rec_t_next", "i1"), endpoint("X_integ_next", "i4"))),
        NetSpec("classify_now", (endpoint("X_classify_now", "Out"), endpoint("X_class_next", "i2"), endpoint("X_class_eff", "i2"), endpoint("X_state_next", "i11"))),
        NetSpec("class_measured", (endpoint("X_class_meas", "Out"), endpoint("X_class_next", "i3"), endpoint("X_class_eff", "i3"))),
        NetSpec("class_effective", (endpoint("X_class_eff", "Out"), endpoint("X_state_next", "i3"), endpoint("X_phase_calc", "i2"))),
        NetSpec("class_next", (endpoint("X_class_next", "Out"), endpoint("M_class", "In"))),
        NetSpec("phase_next", (endpoint("X_phase_calc", "Out"), endpoint("M_phase", "In"), endpoint("X_state_next", "i2"))),
        NetSpec("state_next", (endpoint("X_state_next", "Out"), endpoint("M_state", "In"), endpoint("X_state_t_next", "i2"))),
        NetSpec("trip_timer_next", (endpoint("X_trip_t_next", "Out"), endpoint("M_trip_t", "In"))),
        NetSpec("state_timer_next", (endpoint("X_state_t_next", "Out"), endpoint("M_state_t", "In"))),
        NetSpec("recovery_timer_next", (endpoint("X_rec_t_next", "Out"), endpoint("M_rec_t", "In"))),
        NetSpec("current_reference", (endpoint("X_iref", "Out"), endpoint("X_error", "i1"), endpoint("SCOPE_iref", "In"))),
        NetSpec("current_error", (endpoint("X_error", "Out"), endpoint("X_unsat", "i2"), endpoint("X_freeze", "i2"), endpoint("X_integ_next", "i2"))),
        NetSpec("feedforward_duty", (endpoint("X_ff", "Out"), endpoint("X_unsat", "i1"))),
        NetSpec("unsaturated_pi", (endpoint("X_unsat", "Out"), endpoint("X_pi_clamped", "i1"), endpoint("X_freeze", "i1"))),
        NetSpec("integrator_freeze", (endpoint("X_freeze", "Out"), endpoint("X_integ_next", "i3"))),
        NetSpec("integrator_next", (endpoint("X_integ_next", "Out"), endpoint("M_integ", "In"))),
        NetSpec("pi_duty", (endpoint("X_pi_clamped", "Out"), endpoint("X_duty_target", "i2"))),
        NetSpec("softstart_duty", (endpoint("X_softduty", "Out"), endpoint("X_duty_target", "i3"))),
        NetSpec("duty_next", (endpoint("X_duty_target", "Out"), endpoint("M_duty", "In"))),
        NetSpec("enable_command", (endpoint("X_enable", "Out"), endpoint("AND_pwm_enable", "In2"), endpoint("SCOPE_enable", "In"))),
        NetSpec("pwm_frequency", (endpoint("K_PWM_FREQ", "Out"), endpoint("PWM_gen", "Frequency"))),
        NetSpec("pwm_phase_shift", (endpoint("K_PWM_PHASE", "Out"), endpoint("PWM_gen", "PhaseShift"))),
        NetSpec("pwm_raw", (endpoint("PWM_gen", "Out"), endpoint("AND_pwm_enable", "In1"))),
        NetSpec("oc_threshold", (endpoint("K_OC", "Out"), endpoint("CMP_oc", "In2"))),
        NetSpec("oc_trip", (endpoint("CMP_oc", "Out"), endpoint("NOT_oc", "In")) + ((endpoint("SCOPE_oc_trip", "In"),) if include_stress_signals else ())),
        NetSpec("oc_release", (endpoint("NOT_oc", "Out"), endpoint("AND_gate_oc", "In2")) + ((endpoint("SCOPE_oc_release", "In"),) if include_stress_signals else ())),
        NetSpec("pwm_enabled", (endpoint("AND_pwm_enable", "Out"), endpoint("AND_gate_oc", "In1"))),
        NetSpec("gate_command", (endpoint("AND_gate_oc", "Out"), endpoint("S_main", "In"), endpoint("SCOPE_gate", "In"))),
    ]
    if gate_dynamics:
        nets = nets[:-1]
        nets.extend([
            NetSpec("gate_command_unfiltered", (endpoint("AND_gate_oc", "Out"), endpoint("GATE_DRIVE", "In"))),
            NetSpec("gate_command", (endpoint("GATE_DRIVE", "Out"), endpoint("S_main", "In"), endpoint("SCOPE_gate", "In"))),
        ])
    signals = (
        SignalBinding("duty", "SCOPE_duty - Value", "1", ts),
        SignalBinding("gate", "SCOPE_gate - Value", "1"),
        SignalBinding("measured_current", "SCOPE_iL - Value", "A", ts),
        SignalBinding("input_voltage", "SCOPE_vin - Value", "V", ts),
        SignalBinding("measured_output_voltage", "SCOPE_vout - Value", "V", ts),
        SignalBinding("attainable_current", "SCOPE_iatt - Value", "A", ts),
        SignalBinding("state", "SCOPE_state - Value", "1", ts),
        SignalBinding("phase", "SCOPE_phase - Value", "1", ts),
        SignalBinding("current_reference", "SCOPE_iref - Value", "A", ts),
        SignalBinding("enable", "SCOPE_enable - Value", "1", ts),
    )
    if include_stress_signals:
        signals = signals + (
            SignalBinding("raw_current", "SCOPE_raw_iL - Value", "A"),
            SignalBinding("hardware_oc_trip", "SCOPE_oc_trip - Value", "1"),
            SignalBinding("hardware_oc_release", "SCOPE_oc_release - Value", "1"),
        )
    return devices, nets, signals
