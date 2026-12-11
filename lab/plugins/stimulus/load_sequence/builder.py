from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any


@dataclass(frozen=True)
class FaultEpisode:
    index: int
    label: str
    fault_time_s: float
    load_ohm: float
    clear_time_s: float | None
    episode_end_s: float


def extract_fault_episodes(
    events: list[Any],
    nom_load_ohm: float,
    end_time_s: float,
) -> list[FaultEpisode]:
    nom_threshold = nom_load_ohm - nom_load_ohm / (100 * 100)
    ordered = sorted(events, key=lambda e: float(e.time_s))
    episodes: list[FaultEpisode] = []
    open_ep: dict[str, Any] | None = None
    for ev in ordered:
        t_s = float(ev.time_s)
        load_ohm = float(ev.load_ohm)
        label = str(ev.label)
        if load_ohm < nom_threshold:
            if open_ep is not None:
                episodes.append(
                    FaultEpisode(
                        index=len(episodes),
                        label=str(open_ep["label"]),
                        fault_time_s=float(open_ep["fault_time_s"]),
                        load_ohm=float(open_ep["load_ohm"]),
                        clear_time_s=t_s,
                        episode_end_s=t_s,
                    )
                )
            open_ep = {"label": label, "fault_time_s": t_s, "load_ohm": load_ohm}
        elif open_ep is not None:
            episodes.append(
                FaultEpisode(
                    index=len(episodes),
                    label=str(open_ep["label"]),
                    fault_time_s=float(open_ep["fault_time_s"]),
                    load_ohm=float(open_ep["load_ohm"]),
                    clear_time_s=t_s,
                    episode_end_s=t_s,
                )
            )
            open_ep = None
    if open_ep is not None:
        episodes.append(
            FaultEpisode(
                index=len(episodes),
                label=str(open_ep["label"]),
                fault_time_s=float(open_ep["fault_time_s"]),
                load_ohm=float(open_ep["load_ohm"]),
                clear_time_s=None,
                episode_end_s=float(end_time_s),
            )
        )
    return episodes


def build_steps_events(
    steps: list[tuple[str, float, float]],
) -> tuple[list[Any], float, float]:
    if not steps:
        raise ValueError("steps must contain at least one entry")
    base_load_ohm = max(float(r_ohm) for _, r_ohm, _ in steps)
    eps = base_load_ohm / (1000 * 1000)
    events: list[Any] = []
    t_cursor = 0.0
    prev_ohm: float | None = None
    for label, r_ohm, dur_s in steps:
        r_val = float(r_ohm)
        if prev_ohm is None or abs(r_val - prev_ohm) > eps:
            events.append(SimpleNamespace(time_s=t_cursor, load_ohm=r_val, label=str(label)))
            prev_ohm = r_val
        t_cursor += float(dur_s)
    return events, base_load_ohm, t_cursor


def build_load_sequence_branches(
    events: list[Any],
    nom_load_ohm: float,
    end_time_s: float,
    edge_s: float | None = None,
) -> list[dict[str, Any]]:
    step_edge = edge_s if edge_s is not None else 1.0 / (1000 * 1000 * 10)
    nom_threshold = nom_load_ohm - nom_load_ohm / (100 * 100)
    episodes = extract_fault_episodes(events, nom_load_ohm, end_time_s)
    grouped: dict[float, dict[str, Any]] = {}
    for ep in episodes:
        if ep.load_ohm >= nom_threshold:
            continue
        key = round(ep.load_ohm, 6)
        if key not in grouped:
            grouped[key] = {
                "name": f"seq_{ep.label}_{len(grouped)}",
                "r_target_ohm": ep.load_ohm,
                "events": [],
            }
        pts = grouped[key]["events"]
        if not pts:
            if ep.fault_time_s <= step_edge:
                pts.append((0.0, 1.0))
            else:
                pts.append((0.0, 0.0))
                pts.append((max(step_edge, ep.fault_time_s - step_edge), 0.0))
                pts.append((ep.fault_time_s, 1.0))
        else:
            t_pre = max(pts[-1][0] + step_edge, ep.fault_time_s - step_edge)
            t_on = max(t_pre + step_edge, ep.fault_time_s)
            pts.append((t_pre, 0.0))
            pts.append((t_on, 1.0))
        if ep.clear_time_s is not None and ep.clear_time_s > ep.fault_time_s:
            t_hold = max(pts[-1][0] + step_edge, ep.clear_time_s - step_edge)
            t_off = max(t_hold + step_edge, ep.clear_time_s)
            pts.append((t_hold, 1.0))
            pts.append((t_off, 0.0))
    return list(grouped.values())
