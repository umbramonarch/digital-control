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


def build_load_sequence_branches(
    events: list[Any],
    nom_load_ohm: float,
    end_time_s: float,
    edge_s: float | None = None,
) -> list[dict[str, Any]]:
    step_edge = edge_s if edge_s is not None else 1.0 / (1000 * 1000 * 10)
    episodes = extract_fault_episodes(events, nom_load_ohm, end_time_s)
    grouped: dict[float, dict[str, Any]] = {}
    for ep in episodes:
        key = round(ep.load_ohm, 6)
        if key not in grouped:
            grouped[key] = {
                "name": f"seq_{ep.label}",
                "r_target_ohm": ep.load_ohm,
                "events": [(0.0, 0.0)],
            }
        pts = grouped[key]["events"]
        pts.append((max(0.0, ep.fault_time_s - step_edge), 0.0))
        pts.append((ep.fault_time_s, 1.0))
        if ep.clear_time_s is not None and ep.clear_time_s > ep.fault_time_s:
            pts.append((max(ep.fault_time_s, ep.clear_time_s - step_edge), 1.0))
            pts.append((ep.clear_time_s, 0.0))
    return list(grouped.values())
