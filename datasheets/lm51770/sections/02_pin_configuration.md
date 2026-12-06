# Section 5: Pin Configuration and Functions `[p.4–6]`

Package: **38-Pin DCP HTSSOP + Exposed Thermal PowerPAD** (`9.7 mm × 4.4 mm`) `[p.1, p.4]`.
Pin types: `I` = Input, `O` = Output, `I/O` = Input or Output, `G` = Ground, `P` = Power, `NC` = No Connect `[p.6]`.

## Complete Pinout Table (Ordered by Pin Number 1–38 + PowerPAD) `[p.4–6]`
| Pin | Name | Type | Domain | Role | Page | Description |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | BIAS | I | power_supply | bias_ldo_input | p.4 | Optional input to the VCC bias regulator. Powering VCC from an external supply instead of VIN can reduce power loss at high VIN. If the bias pin supply is not used in the application connect the pin GND. |
| 2 | NC | NC | no_connect | no_connect | p.5 | No internal connection |
| 3 | VIN | I | power_supply | input_supply_and_sense | p.6 | The input supply and sense input of the device. Connect VIN to the supply voltage of the power stage. |
| 4 | EN/UVLO | I | enable_protection | enable_and_uvlo | p.5 | Enable pin. The pin enables or disables the device. If the pin is less than 0.6 V, the device shuts down. Raise the pin above 0.65 V to enable the device. This pin is the enable pin for the device internal reference circuit and input voltage UVLO comparator input. |
| 5 | NC | NC | no_connect | no_connect | p.5 | No internal connection |
| 6 | IMONOUT | O | current_monitor_limit | avg_current_monitor_or_limit_comp | p.5 | Current monitor output pin. Output of the voltage-controlled current source of the optional current monitor. Connect the pin to a resistor to sense the voltage across. If the output or input current sense amplifier is configured as current limiter, an external RC network connected between IMONOUT and AGND compensates the regulator of the current feedback loop. Connect the IMONOUT pin to VCC to disable the block and reduce the quiescent current. |
| 7 | nFLT | O | enable_protection | fault_and_pgood_open_drain | p.5 | Open-drain output pin for fault indication or power good. This pin is pulled low when FB is outside a +/-10% regulation window around the nominal output voltage. If the nFLT pin function is not used the pin can be kept floating. |
| 8 | HO1_LL | O | gate_drive | buck_high_side_logic_level_pwm | p.5 | Logic level output of the HO1 gate signal. Connect this ground reference PWM signal to an optional external gate-driver input. If the function is not used, make no external connection to this pin. |
| 9 | HO2_LL | O | gate_drive | boost_high_side_logic_level_pwm | p.5 | Logic level output of the HO2 gate signal. Connect this ground reference PWM signal to an optional external gate-driver input. If the function is not used, make no external connection to this pin. |
| 10 | DTRK | I | voltage_control | digital_pwm_vout_tracking | p.4 | Digital PWM input pin for the dynamical output voltage tracking. Do not leave this pin floating. If this function is not used, connect the pin to VCC or GND. |
| 11 | SYNC | I | timing_config | clock_sync_and_ilim_polarity_strap | p.6 | Synchronization clock input. The internal oscillator can be synchronized to an external clock during operation. If the output or input current sense amplifier is configured as a current limiter, pulling this pin low during start-up switches the current limit direction to a negative polarity. Do not leave this pin floating. If this function is not used, connect the pin to VCC. |
| 12 | MODE | I | timing_config | psm_or_fpwm_mode_select | p.5 | Digital input to select device operation mode. If the pin is pulled low, power save mode (PSM) is enabled. If the pin is pulled high, the forced PWM or CCM operation is enabled. The configuration can be changed dynamically during operation. Do not leave this pin floating. |
| 13 | CFG | I/O | timing_config | r2d_configuration_strap | p.4 | Device configuration pin. Connect a resistor between the CFG pin and AGND to select the device operation for spread spectrum (DRSS), short circuit protection (hiccup mode), PSM entry threshold, and current limit or current monitor. |
| 14 | SLOPE | I | current_loop | slope_compensation_resistor | p.5 | A resistor connected between the SLOPE pin and AGND provides the slope compensation ramp for stable current mode operation in both buck and boost mode. |
| 15 | RT | I/O | timing_config | oscillator_frequency_programming | p.5 | Switching frequency programming pin. An external resistor is connected to the RT pin and AGND to set the switching frequency. |
| 16 | SS/ATRK | I/O | voltage_control | soft_start_and_analog_vout_tracking | p.6 | Soft-start programming pin. A capacitor between the SS pin and AGND pin programs soft-start time. Analog output voltage tracking pin. The VOUT regulation target can be programmed by connecting the pin to a variable voltage reference (for example, through a digital to analog converter). The internal circuit selects the lowest voltage applied to the pin. |
| 17 | AGND | G | ground | analog_ground | p.4 | Analog ground of the device |
| 18 | COMP | O | voltage_control | error_amplifier_output_and_ipeak_cmd | p.4 | Output of the error amplifier. An external RC network connected between COMP and AGND compensates the regulator of the output voltage feedback loop. COMP voltage accurately sets the bidirectional nominal peak inductor current command. |
| 19 | FB | I | voltage_control | output_voltage_feedback | p.5 | Feedback pin for output voltage regulation. Connect a resistor divider network from the output of the converter to the FB pin. Connecting FB above VT+(SEL,iFB) (2.5 V typ, e.g. to VCC) at start-up latches internal 1/20 feedback divider mode (24 V typ on LM517701). |
| 20 | VOUT | I | power_sense | output_voltage_sense_and_ovp2 | p.6 | VOUT sense input. Connect to the power stage output rail. |
| 21 | NC | NC | no_connect | no_connect | p.5 | No internal connection |
| 22 | ISNSN | I | current_monitor_limit | avg_current_sense_negative | p.5 | Negative sense input of the output or input current sense amplifier. An optional current sense resistor connected between ISNSN and ISNSP can be located either on the input side or on the output side of the power stage. In case the current monitor is disabled connect ISNSN to ground. |
| 23 | ISNSP | I | current_monitor_limit | avg_current_sense_positive | p.5 | Positive sense input of the output or input current sense amplifier. An optional current sense resistor connected between ISNSN and ISNSP can be located either on the input side or on the output side of the power stage. In case the current monitor is disabled connect ISNSP (datasheet prints ISNSN) to ground. |
| 24 | NC | NC | no_connect | no_connect | p.5 | No internal connection |
| 25 | SW2 | P | gate_drive | boost_half_bridge_switch_node | p.6 | Inductor switch node for the boost half-bridge |
| 26 | HB2 | P | gate_drive | boost_bootstrap_supply | p.5 | Bootstrap supply pin for boost half-bridge. An external capacitor is required between the HB2 pin and the SW2 pin, respectively, to provide bias to the high-side MOSFET gate driver. |
| 27 | HO2 | O | gate_drive | boost_high_side_gate_driver | p.5 | High-side gate driver output for the boost half-bridge |
| 28 | NC | NC | no_connect | no_connect | p.5 | No internal connection |
| 29 | LO2 | O | gate_drive | boost_low_side_gate_driver | p.5 | Low-side gate driver output for the boost half-bridge |
| 30 | PGND | G | ground | power_ground | p.5 | Power ground. This pin is the high current ground connection to the low-side gate drivers and for the internal VCC regulator. |
| 31 | VCC | P | power_supply | internal_5v_ldo_output | p.6 | Internal linear bias regulator output. Connect a ceramic decoupling capacitor (>=10 uF effective) from VCC to PGND. |
| 32 | LO1 | O | gate_drive | buck_low_side_gate_driver | p.5 | Low-side gate driver output for the buck half-bridge |
| 33 | NC | NC | no_connect | no_connect | p.5 | No internal connection |
| 34 | HO1 | O | gate_drive | buck_high_side_gate_driver | p.5 | High-side gate driver output for the buck half-bridge |
| 35 | HB1 | P | gate_drive | buck_bootstrap_supply | p.5 | Bootstrap supply pin for buck half-bridge. An external capacitor is required between the HB1 pin and the SW1 pin, respectively, to provide bias to the high-side MOSFET gate driver (and supplies internal peak current sense amplifier). |
| 36 | SW1 | P | gate_drive | buck_half_bridge_switch_node | p.6 | Inductor switch node for the buck half-bridge |
| 37 | CSA | I | current_loop | inductor_peak_current_sense_positive | p.4 | Inductor peak current sensor positive input. Connect CSA to the positive (SW1) side of the external current sense resistor using a low-current Kelvin connection. |
| 38 | CSB | I | current_loop | inductor_peak_current_sense_negative | p.4 | Inductor peak current sensor negative input. Connect CSB to the negative (inductor) side of the external current sense resistor using a low-current Kelvin connection. |
| PAD | PowerPAD | G | ground | exposed_thermal_pad | p.5 | Connect the PowerPAD to the analog ground. Use thermal vias to connect to a PCB ground plane for improved power dissipation. |

## Critical Pin-Strapping & Bidirectional Notes `[p.4–6, p.29, p.34, p.38]`
- **Never leave floating**: `DTRK` (tie to `VCC` or `GND`), `MODE` (tie High for fPWM / Low for PSM), `SYNC` (tie to `VCC` for positive current limit or `GND` for negative current limit if unused).
- **`SYNC` dual function `[p.6, p.29, p.34]`**: Sampled at start-up (from `EN` rising until soft-start starts) to latch average current limit polarity (`LOW` = negative/reverse current limit; `HIGH`/clock = positive current limit).
- **`IMONOUT` disable `[p.5, p.34]`**: Tie to `VCC` at start-up and tie `ISNSP`/`ISNSN` to `GND` to disable average current monitor/limiter and save quiescent current.
- **`FB` internal divider latch `[p.12, p.29]`**: Pulling `FB > 2.5 V` (e.g. `VCC`) at start-up latches internal `K = 1/20` feedback divider mode (24 V default on `LM517701`).
- **`HB1` bootstrap requirement `[p.40]`**: Even when using external gate drivers via `HO1_LL`/`HO2_LL`, keep bootstrap capacitors on `HB1`/`HB2` because `HB1` powers the internal `CSA`/`CSB` peak current sense amplifier.
