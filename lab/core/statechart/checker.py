from collections import deque
from dataclasses import dataclass
from lab.core.schema.statechart import StatechartModel
from lab.core.statechart.interpreter import FsmSnapshot, initial_snapshot, step_snapshot


@dataclass(frozen=True)
class CheckResult:
    ok: bool
    states_explored: int
    transitions_explored: int
    violations: list[str]
    counterexample: list[str]


def check_statechart(model: StatechartModel) -> CheckResult:
    init = initial_snapshot(model)
    bands = [b.name for b in model.bands]
    timer_states = {s.name for s in model.states if s.duration_s > 0.0}
    state_by_name = {s.name: s for s in model.states}

    visited: dict[tuple[str, int, int], FsmSnapshot] = {_key(init): init}
    parent: dict[tuple[str, int, int], tuple[tuple[str, int, int] | None, str]] = {_key(init): (None, "INIT")}
    edges: dict[tuple[str, int, int], list[tuple[tuple[str, int, int], str]]] = {}
    queue: deque[FsmSnapshot] = deque([init])
    tx_count = 0

    while queue:
        cur = queue.popleft()
        ck = _key(cur)
        edges[ck] = []
        timer_choices = [False, True] if (cur.state in timer_states and cur.state != "Detect") else [False]
        for band in bands:
            for t_exp in timer_choices:
                nxt = step_snapshot(model, cur, band, timer_expired=t_exp)
                nk = _key(nxt)
                label = f"{cur.state} --[{band},timer={t_exp}/{nxt.action}]--> {nxt.state}"
                edges[ck].append((nk, label))
                tx_count += 1
                if nk not in visited:
                    visited[nk] = nxt
                    parent[nk] = (ck, label)
                    queue.append(nxt)

    violations: list[str] = []
    counterexample: list[str] = []

    def _fail(msg: str, bad_key: tuple[str, int, int] | None = None) -> None:
        violations.append(msg)
        if not counterexample and bad_key is not None:
            counterexample.extend(_trace_to(parent, bad_key))

    for k, snap in visited.items():
        if snap.state == "Latched" and snap.pwm_enabled:
            _fail("invariant: pwm_enabled is True inside Latched", k)
        if snap.fault_class == 2 and snap.state == "Phase1":
            _fail("invariant: class 2 entered Phase1", k)
        if snap.fault_class == 3 and snap.state in ("Phase1", "Phase2"):
            _fail(f"invariant: class 3 entered {snap.state}", k)
        if not edges.get(k):
            _fail(f"deadlock: no outgoing transitions from {snap.state}", k)

    latched = state_by_name.get("Latched")
    if latched is None or latched.duration_s < model.invariants.min_latch_off_s:
        _fail("invariant: Latched duration below min_latch_off_s")

    reached_states = {s.state for s in visited.values()}
    for req in model.invariants.required_states:
        if req not in reached_states:
            _fail(f"reachability: required state {req} is unreachable")

    soft_detect_ok = False
    for tr in model.transitions:
        if tr.from_state == "SoftStart" and tr.to_state == "Detect":
            if {"class_3", "class_2", "class_1"}.issubset(set(tr.bands)):
                soft_detect_ok = True
    if not soft_detect_ok:
        _fail("invariant: protection not fully armed in SoftStart")

    for k, snap in visited.items():
        if snap.state in ("Phase1", "Phase2", "Phase3"):
            for nk, label in edges[k]:
                ns = visited[nk]
                if ns.state in ("Phase1", "Phase2", "Phase3") and ns.iref_a > snap.iref_a:
                    _fail(f"invariant: iref increased on {label}", nk)

    fault_states = {"Classify", "Phase1", "Phase2", "Phase3"}
    for k, snap in visited.items():
        if snap.state in fault_states:
            if not _can_reach_latched(k, visited, edges, fault_states):
                _fail(f"liveness: fault state {snap.state} (class={snap.fault_class}) cannot reach Latched", k)
            if _has_non_progress_cycle(k, visited, edges, fault_states):
                _fail(f"liveness: fault state {snap.state} has cycle bypassing Latched", k)

    max_dc_ticks = _max_detect_classify_ticks(visited, edges)
    if max_dc_ticks is None or max_dc_ticks > model.invariants.max_detect_classify_ticks:
        _fail(f"latency: detect+classify ticks {max_dc_ticks} exceeds {model.invariants.max_detect_classify_ticks}")

    return CheckResult(
        ok=len(violations) == 0,
        states_explored=len(visited),
        transitions_explored=tx_count,
        violations=violations,
        counterexample=counterexample,
    )


def _key(snap: FsmSnapshot) -> tuple[str, int, int]:
    return (snap.state, snap.fault_class, snap.detect_tick)


def _trace_to(
    parent: dict[tuple[str, int, int], tuple[tuple[str, int, int] | None, str]],
    target: tuple[str, int, int],
) -> list[str]:
    steps: list[str] = []
    cur: tuple[str, int, int] | None = target
    while cur is not None:
        prev, label = parent[cur]
        steps.append(label)
        cur = prev
    steps.reverse()
    return steps


def _can_reach_latched(
    start: tuple[str, int, int],
    visited: dict[tuple[str, int, int], FsmSnapshot],
    edges: dict[tuple[str, int, int], list[tuple[tuple[str, int, int], str]]],
    fault_states: set[str],
) -> bool:
    seen = {start}
    q = deque([start])
    while q:
        cur = q.popleft()
        for nk, _ in edges[cur]:
            ns = visited[nk]
            if ns.state == "Latched":
                return True
            if ns.state in fault_states and nk not in seen:
                seen.add(nk)
                q.append(nk)
    return False


def _has_non_progress_cycle(
    start: tuple[str, int, int],
    visited: dict[tuple[str, int, int], FsmSnapshot],
    edges: dict[tuple[str, int, int], list[tuple[tuple[str, int, int], str]]],
    fault_states: set[str],
) -> bool:
    for nk, _ in edges[start]:
        if nk == start:
            continue
        ns = visited[nk]
        if ns.state not in fault_states:
            continue
        if _reachable_within(nk, start, visited, edges, fault_states):
            return True
    return False


def _reachable_within(
    src: tuple[str, int, int],
    dst: tuple[str, int, int],
    visited: dict[tuple[str, int, int], FsmSnapshot],
    edges: dict[tuple[str, int, int], list[tuple[tuple[str, int, int], str]]],
    allowed: set[str],
) -> bool:
    seen = {src}
    q = deque([src])
    while q:
        cur = q.popleft()
        if cur == dst:
            return True
        for nk, _ in edges[cur]:
            if visited[nk].state in allowed and nk not in seen:
                seen.add(nk)
                q.append(nk)
    return False


def _max_detect_classify_ticks(
    visited: dict[tuple[str, int, int], FsmSnapshot],
    edges: dict[tuple[str, int, int], list[tuple[tuple[str, int, int], str]]],
) -> int | None:
    limiting = {"Phase1", "Phase2", "Phase3"}
    worst = 0
    for k, snap in visited.items():
        if snap.state != "Detect" or snap.detect_tick != 1:
            continue
        q: deque[tuple[tuple[str, int, int], int]] = deque([(k, 1)])
        seen = {k}
        found_for_entry = False
        while q:
            cur, dist = q.popleft()
            for nk, _ in edges[cur]:
                ns = visited[nk]
                if ns.state in limiting:
                    worst = max(worst, dist + 1)
                    found_for_entry = True
                elif ns.state in ("Detect", "Classify") and nk not in seen:
                    seen.add(nk)
                    q.append((nk, dist + 1))
        if not found_for_entry:
            return None
    return worst
