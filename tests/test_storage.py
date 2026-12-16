"""Tests for the simulator and SQLite storage."""
import io

import pytest

from wattwatch import EnergyStore, HouseholdSimulator, Reading, integrate_energy_kwh


class TestSimulator:
    def test_deterministic(self):
        a = HouseholdSimulator(seed=7).generate(1000.0, 10)
        b = HouseholdSimulator(seed=7).generate(1000.0, 10)
        assert a == b

    def test_ranges_over_a_day(self):
        readings = HouseholdSimulator(seed=2077).generate(1_700_000_000.0, 1440, 60.0)
        assert len(readings) == 1440
        assert all(210.0 <= r.voltage <= 250.0 for r in readings)
        assert all(0.82 <= r.power_factor <= 0.99 for r in readings)
        assert all(r.current > 0 for r in readings)
        assert max(r.real_power for r in readings) > 600.0
        assert integrate_energy_kwh(readings) > 1.0


class TestStorage:
    def _store_with(self, tmp_path, name="t.db"):
        store = EnergyStore(str(tmp_path / name))
        store.add_reading(Reading(ts=0.0, voltage=200.0, current=0.5, power_factor=1.0))
        store.add_reading(Reading(ts=3600.0, voltage=200.0, current=1.0, power_factor=1.0))
        return store

    def test_stats(self, tmp_path):
        store = self._store_with(tmp_path)
        s = store.stats()
        assert s["readings"] == 2
        assert s["avg_power_w"] == pytest.approx(150.0)
        assert s["peak_power_w"] == pytest.approx(200.0)
        # trapezoid: 0.5*(100+200)W * 3600s = 0.15 kWh
        assert s["total_energy_kwh"] == pytest.approx(0.15)
        assert s["first_ts"] == 0.0 and s["last_ts"] == 3600.0

    def test_fetch_since(self, tmp_path):
        store = self._store_with(tmp_path)
        assert len(store.fetch(since=1800.0)) == 1
        assert len(store.fetch()) == 2

    def test_csv_export(self, tmp_path):
        store = self._store_with(tmp_path)
        buf = io.StringIO()
        n = store.export_csv(buf)
        lines = buf.getvalue().splitlines()
        assert n == 2
        assert lines[0].startswith("ts,voltage_v")
        assert len(lines) == 3

    def test_persistence(self, tmp_path):
        db = tmp_path / "persist.db"
        store = EnergyStore(str(db))
        store.add_reading(Reading(ts=0.0, voltage=230.0, current=1.0, power_factor=0.9))
        store.close()
        reopened = EnergyStore(str(db))
        assert reopened.stats()["readings"] == 1
