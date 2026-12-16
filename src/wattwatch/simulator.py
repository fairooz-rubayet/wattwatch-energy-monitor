"""Seeded household-load simulator (no physical measurement implied).

Produces voltage/current/power-factor samples from a daily load curve
plus stochastic appliance events (kettle/heater bursts, fridge cycling).
Deterministic for a given seed, which keeps tests and demos stable.
"""
from __future__ import annotations

import math
import random
from typing import List

from .core import Reading


class HouseholdSimulator:
    def __init__(self, seed: int = 2077, nominal_voltage: float = 230.0):
        self._rng = random.Random(seed)
        self.nominal_voltage = nominal_voltage
        self._burst_watts = 0.0
        self._burst_remaining = 0

    def _base_power(self, hour: float) -> float:
        # smooth daily curve: quiet night, morning bump, evening peak
        morning = 320.0 * math.exp(-((hour - 7.0) ** 2) / 2.0)
        evening = 620.0 * math.exp(-((hour - 19.0) ** 2) / 1.8)
        night = 55.0
        return night + morning + evening

    def _step_power(self, hour: float) -> float:
        rng = self._rng
        if self._burst_remaining <= 0 and rng.random() < 0.012:
            self._burst_watts = rng.uniform(900.0, 2100.0)
            self._burst_remaining = rng.randint(2, 6)
        burst = 0.0
        if self._burst_remaining > 0:
            burst = self._burst_watts * rng.uniform(0.92, 1.0)
            self._burst_remaining -= 1
        fridge = 110.0 if (int(hour * 6) % 3 in (0, 1)) else 0.0
        return max(5.0, self._base_power(hour) + fridge + burst + rng.uniform(-18, 18))

    def generate(self, start_ts: float, steps: int, interval_s: float = 60.0) -> List[Reading]:
        rng = self._rng
        readings: List[Reading] = []
        for i in range(steps):
            ts = start_ts + i * interval_s
            hour = (ts / 3600.0) % 24.0
            power = self._step_power(hour)
            voltage = self.nominal_voltage + rng.uniform(-4.0, 4.0)
            if power > 1800.0:  # voltage sag under heavy load
                voltage -= rng.uniform(2.0, 7.0)
            pf = min(0.99, max(0.82, 0.94 + rng.uniform(-0.05, 0.05)))
            current = power / (voltage * pf)
            readings.append(Reading(ts=ts, voltage=voltage,
                                    current=current, power_factor=pf))
        return readings
