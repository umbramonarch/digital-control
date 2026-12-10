from dataclasses import dataclass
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


def build_pwl_branch(
    name: str,
    r_target_ohm: float,
    t_on_s: float,
    t_off_s: float | None = None,
    edge_s: float | None = None,
) -> dict[str, Any]:
    step_edge = edge_s if edge_s is not None else 1.0 / (1000 * 1000 * 10)
    pts: list[tuple[float, float]] = [
        (0.0, 0.0),
        (max(0.0, t_on_s - step_edge), 0.0),
        (t_on_s, 1.0),
    ]
    if t_off_s is not None and t_off_s > t_on_s:
        pts.append((max(t_on_s, t_off_s - step_edge), 1.0))
        pts.append((t_off_s, 0.0))
    return {
        "name": name,
        "r_target_ohm": float(r_target_ohm),
        "events": pts,
    }
