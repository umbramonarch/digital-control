from dataclasses import dataclass
from lab.core.schema.statechart import StateDef, StatechartModel


@dataclass(frozen=True)
class FsmSnapshot:
    state: str
    fault_class: int
    detect_tick: int
    pwm_enabled: bool
    iref_a: float
    action: str


def initial_snapshot(model: StatechartModel) -> FsmSnapshot:
    st = _state_map(model)[model.initial_state]
    return FsmSnapshot(
        state=st.name,
        fault_class=0,
        detect_tick=0,
        pwm_enabled=st.pwm_enabled,
        iref_a=st.iref_a,
        action="INIT",
    )


def step_snapshot(
    model: StatechartModel,
    snap: FsmSnapshot,
    band: str,
    timer_expired: bool = False,
) -> FsmSnapshot:
    states = _state_map(model)
    effective_timer = timer_expired
    if snap.state == "Detect" and snap.detect_tick + 1 >= model.detect_ticks:
        effective_timer = True

    for tr in model.transitions:
        if tr.from_state != snap.state:
            continue
        if band not in tr.bands:
            continue
        if tr.timer_required and not effective_timer:
            continue
        nxt = states[tr.to_state]
        fc = tr.fault_class_out if tr.fault_class_out is not None else snap.fault_class
        dt = 1 if nxt.name == "Detect" else 0
        return FsmSnapshot(
            state=nxt.name,
            fault_class=fc,
            detect_tick=dt,
            pwm_enabled=nxt.pwm_enabled,
            iref_a=nxt.iref_a,
            action=tr.action,
        )

    dt_stay = snap.detect_tick + 1 if snap.state == "Detect" else 0
    return FsmSnapshot(
        state=snap.state,
        fault_class=snap.fault_class,
        detect_tick=dt_stay,
        pwm_enabled=snap.pwm_enabled,
        iref_a=snap.iref_a,
        action="HOLD",
    )


def classify_band(
    i_meas_a: float,
    i_att_a: float,
    vout_v: float,
    trip_a: float,
    release_a: float,
    class1_a: float,
    class2_a: float,
    v_floor_v: float,
) -> str:
    if i_att_a >= class1_a or vout_v < v_floor_v:
        return "class_1"
    if i_att_a >= class2_a:
        return "class_2"
    if i_meas_a >= trip_a or i_att_a >= trip_a:
        return "class_3"
    if i_meas_a >= release_a:
        return "hysteresis"
    return "below_release"


def _state_map(model: StatechartModel) -> dict[str, StateDef]:
    return {s.name: s for s in model.states}
