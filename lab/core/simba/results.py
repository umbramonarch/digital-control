from dataclasses import dataclass
from typing import Any
import numpy as np


@dataclass(frozen=True)
class WaveformSignal:
    key: str
    unit: str
    time_s: np.ndarray
    values: np.ndarray
    time_source: str


def extract_signals(job: Any, bindings: list[Any], end_time_s: float) -> dict[str, WaveformSignal]:
    available = {str(sig.Name): sig for sig in job.Signals}
    out: dict[str, WaveformSignal] = {}
    for b in bindings:
        sig = available.get(b.simba_name)
        if sig is None:
            matches = [s for name, s in available.items() if b.simba_name in name]
            if len(matches) == 1:
                sig = matches[0]
        if sig is None:
            raise KeyError(f"missing SIMBA signal {b.simba_name}; available={sorted(available)}")
        values = _to_array(sig.DataPoints)
        times = _to_array(sig.TimePoints)
        if len(times) == len(values) and len(times) > 0:
            t_arr = times
            source = "solver_timepoints"
        elif b.uniform_ts_s is not None:
            t_arr = np.arange(len(values), dtype=float) * float(b.uniform_ts_s)
            source = "uniform_sampling_grid"
        else:
            t_arr = np.linspace(0.0, float(end_time_s), len(values))
            source = "endpoint_reconstructed_grid"
        out[b.key] = WaveformSignal(
            key=b.key,
            unit=b.unit,
            time_s=t_arr,
            values=values,
            time_source=source,
        )
    return out


def _to_array(seq: Any) -> np.ndarray:
    if seq is None:
        return np.empty(0, dtype=float)
    try:
        arr = np.asarray(seq, dtype=float)
        if arr.dtype != object:
            return arr
    except (TypeError, ValueError):
        pass
    return np.fromiter(seq, dtype=float)
