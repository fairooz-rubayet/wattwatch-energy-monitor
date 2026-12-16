"""Tests for the HTTP dashboard/API server (real socket, ephemeral port)."""
import json
import threading
import urllib.error
import urllib.request

import pytest

from wattwatch import EnergyStore, HouseholdSimulator
from wattwatch.server import make_server


@pytest.fixture()
def base_url():
    store = EnergyStore(":memory:")
    readings = HouseholdSimulator(seed=11).generate(1_700_000_000.0, 120, 60.0)
    store.add_many(readings)
    server = make_server("127.0.0.1", 0, store)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield "http://127.0.0.1:%d" % server.server_address[1]
    server.shutdown()
    server.server_close()
    store.close()


def get(url):
    with urllib.request.urlopen(url, timeout=10) as resp:
        return resp.status, resp.headers.get_content_type(), resp.read().decode()


def post(url, payload):
    req = urllib.request.Request(url, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"},
                                 method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode())


class TestServer:
    def test_dashboard(self, base_url):
        status, ctype, body = get(base_url + "/")
        assert status == 200
        assert "WattWatch" in body and "canvas" in body

    def test_stats_api(self, base_url):
        status, _c, body = get(base_url + "/api/stats")
        data = json.loads(body)
        assert status == 200
        assert data["readings"] == 120
        assert data["total_energy_kwh"] > 0
        assert isinstance(data["anomalies"], list)

    def test_readings_limit(self, base_url):
        _s, _c, body = get(base_url + "/api/readings?limit=5")
        assert len(json.loads(body)["readings"]) == 5

    def test_csv_export(self, base_url):
        status, ctype, body = get(base_url + "/api/export.csv")
        assert status == 200
        assert body.splitlines()[0].startswith("ts,voltage_v")
        assert len(body.splitlines()) == 121

    def test_inject_valid(self, base_url):
        status, row = post(base_url + "/api/inject",
                           {"voltage": 230.0, "current": 2.0, "power_factor": 0.9})
        assert status == 201
        assert row["real_power_w"] == pytest.approx(414.0)
        _s, _c, body = get(base_url + "/api/stats")
        assert json.loads(body)["readings"] == 121

    def test_inject_invalid(self, base_url):
        status, row = post(base_url + "/api/inject",
                           {"voltage": 230.0, "current": 2.0, "power_factor": 1.5})
        assert status == 400
        assert "error" in row

    def test_unknown_path_404(self, base_url):
        with pytest.raises(urllib.error.HTTPError) as exc:
            get(base_url + "/nope")
        assert exc.value.code == 404
