"""Core electrical maths: readings, power, energy, anomaly detection.

Real power and apparent power are kept distinct throughout:

* apparent power  ``S = Vrms * Irms``            (volt-amperes, VA)
* real power      ``P = Vrms * Irms * PF``       (watts, W)
* energy          ``E = integral of P dt``       (kWh after scaling)

Only real power does useful work and only real power is billed /
integrated into energy consumption.
"""
from __future__ import annotations

import math
import statistics
from dataclasses import dataclass
from typing import List, Sequence


@dataclass(frozen=True)
class Reading:
    ts: float            # epoch seconds (simulated clock)
    voltage: float       # Vrms
    current: float       # Irms
    power_factor: float  # 0..1

    def __post_init__(self):
        if self.voltage < 0 or self.current < 0:
            raise ValueError("voltage and current must be non-negative")
        if not (0.0 <= self.power_factor <= 1.0):
            raise ValueError("power factor must be in [0, 1], got %r" % self.power_factor)

    @property
    def apparent_power(self) -> float:
        """S = Vrms * Irms (VA)."""
        return self.voltage * self.current

    @property
    def real_power(self) -> float:
        """P = Vrms * Irms * PF (W)."""
        return self.apparent_power * self.power_factor

    def to_dict(self) -> dict:
        return {
            "ts": self.ts,
            "voltage_v": round(self.voltage, 3),
            "current_a": round(self.current, 4),
            "power_factor": round(self.power_factor, 4),
            "real_power_w": round(self.real_power, 2),
            "apparent_power_va": round(self.apparent_power, 2),
        }


def integrate_energy_kwh(readings: Sequence[Reading]) -> float:
    """Trapezoidal integral of real power over time, in kWh."""
    ordered = sorted(readings, key=lambda r: r.ts)
    total_joules = 0.0
    for prev, cur in zip(ordered, ordered[1:]):
        dt = cur.ts - prev.ts
        if dt < 0:
            continue
        total_joules += 0.5 * (prev.real_power + cur.real_power) * dt
    return total_joules / 3_600_000.0


def detect_anomalies(
    readings: Sequence[Reading],
    window: int = 20,
    z_threshold: float = 3.5,
    min_deviation_w: float = 75.0,
) -> List[dict]:
    """Flag readings whose real power deviates from the recent baseline.

    Baseline = mean/std of the preceding ``window`` readings; a point is
    anomalous when ``|P - mean| > z_threshold * std`` **and** the absolute
    deviation exceeds ``min_deviation_w`` (so ordinary noise on a quiet
    circuit never alarms).
    """
    anomalies: List[dict] = []
    powers = [r.real_power for r in readings]
    for i in range(window, len(powers)):
        history = powers[i - window:i]
        mean = statistics.fmean(history)
        std = statistics.pstdev(history) if len(history) > 1 else 0.0
        deviation = powers[i] - mean
        if abs(deviation) <= min_deviation_w:
            continue
        z = abs(deviation) / std if std > 1e-9 else math.inf
        if z > z_threshold:
            anomalies.append({
                "index": i,
                "ts": readings[i].ts,
                "real_power_w": round(powers[i], 2),
                "baseline_w": round(mean, 2),
                "z_score": round(z, 2) if math.isfinite(z) else None,
            })
    return anomalies
