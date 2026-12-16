"""Tests for the wattwatch CLI and MQTT interface."""
import json

from wattwatch import MqttPublisher
from wattwatch.cli import main


class TestCli:
    def test_demo(self, capsys):
        assert main(["demo"]) == 0
        out = capsys.readouterr().out
        assert "demo OK" in out
        assert "total energy" in out
        assert "anomalies" in out

    def test_simulate_writes_db(self, tmp_path, capsys):
        db = tmp_path / "sim.db"
        assert main(["simulate", "--hours", "1", "--db", str(db)]) == 0
        assert db.exists()
        assert "seeded 60 readings" in capsys.readouterr().out


class TestMqtt:
    def test_disabled_without_broker(self):
        pub = MqttPublisher(host="127.0.0.1", port=1)
        assert pub.publish_reading({"ts": 0}) is False
