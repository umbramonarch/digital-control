# Iron Law: Diagnose Root-Cause Physics — Never Loosen Bounds to Force a Pass

When a simulation metric fails, a Bode margin dips, or an overload waveform rings:

1. **Trace to Physical Equations**:
   - Check Boost/Buck-Boost RHP zero ($f_{\text{rhpz}} = \frac{R_{\text{load}}(1-D)^2}{2\pi L}$), LC double pole, bulk capacitor ESR zero, or peak current-mode subharmonic slope stability ($m_a \ge 0.5 m_2$).
   - Check resistive droop ($I \cdot (2 R_{DS(\text{on})} + R_{\text{DCR}} + R_{\text{shunt}})$) and steady-state duty shift before modifying check windows.
2. **Never Mask Bugs**:
   - Never widen acceptance tolerances blindly, disable checks, or distort physical time constants to make a suite turn green.
   - If a parasitic effect shifts steady-state losses vs an ideal model, document the exact analytical drop (in V / A / W) from `spec.star` parameters.
