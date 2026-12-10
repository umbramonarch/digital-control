import numpy as np


def pi_z(kp: float, ki: float, ts_s: float, z: np.ndarray) -> np.ndarray:
    return kp + ki * ts_s * z / (z - 1.0)
