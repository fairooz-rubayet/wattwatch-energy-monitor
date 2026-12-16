"""Tests for electrical maths and anomaly detection."""
import pytest

from wattwatch import Reading, detect_anomalies, integrate_energy_kwh


class TestPower:
    def test_apparent_and_real(self):
        r = Reading(ts=0.0, voltage=230.0, current=2.0, power_factor=0.9)
        assert r.apparent_power == pytest.approx(460.0)
        assert r.real_power == pytest.approx(414.0)

    def test_real_equals_apparent_at_pf_one(self):
        r = Reading(ts=0.0, voltage=100.0, current=1.5, power_factor=1.0)
        assert r.real_power == r.apparent_power

    def test_validation(self):
        with pytest.raises(ValueError):
            Reading(ts=0.0, voltage=-1.0, current=1.0, power_factor=0.9)
        with pytest.raises(ValueError):
            Reading(ts=0.0, voltage=230.0, current=1.0, power_factor=1.2)
        with pytest.raises(ValueError):
            Reading(ts=0.0, voltage=230.0, current=1.0, power_factor=-0.1)

    def test_to_dict(self):
        d = Reading(ts=5.0, voltage=230.0, current=2.0, power_factor=0.9).to_dict()
        assert d["real_power_w"] == 414.0
        assert d["apparent_power_va"] == 460.0


def reading_at(ts, watts):
    return Reading(ts=ts, voltage=230.0, current=watts / 230.0, power_factor=1.0)


class TestEnergy:
    def test_trapezoid_known_value(self):
        rs = [reading_at(0.0, 100.0), reading_at(3600.0, 200.0)]
        assert integrate_energy_kwh(rs) == pytest.approx(0.15)

    def test_constant_load(self):
        rs = [reading_at(float(t), 1000.0) for t in (0, 1800, 3600)]
        assert integrate_energy_kwh(rs) == pytest.approx(1.0)

    def test_single_reading_zero(self):
        assert integrate_energy_kwh([reading_at(0.0, 500.0)]) == 0.0

    def test_empty_zero(self):
        assert integrate_energy_kwh([]) == 0.0


class TestAnomalies:
    def test_spike_detected(self):
        rs = [reading_at(float(i * 60), 99.0 if i % 2 else 101.0) for i in range(40)]
        rs.append(reading_at(40 * 60.0, 1500.0))
        found = detect_anomalies(rs, window=20)
        assert [a["index"] for a in found] == [40]

    def test_quiet_series_no_anomalies(self):
        rs = [reading_at(float(i * 60), 100.0) for i in range(50)]
        assert detect_anomalies(rs) == []

    def test_small_deviation_ignored(self):
        rs = [reading_at(float(i * 60), 100.0) for i in range(30)]
        rs.append(reading_at(1800.0, 120.0))
        assert detect_anomalies(rs) == []
