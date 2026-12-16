"""Dependency-free HTTP server: dashboard + JSON API + CSV export.

Routes:
    GET  /                  live dashboard (inline HTML/CSS/JS, no CDN)
    GET  /api/readings      JSON readings (?since=<epoch>&limit=<n>)
    GET  /api/stats         totals + anomaly count
    GET  /api/export.csv    full history as CSV download
    POST /api/inject        {"voltage":..,"current":..,"power_factor":..}
                            optionally {"ts":..}; 201 with the stored row
"""
from __future__ import annotations

import io
import json
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Optional

from .core import Reading, detect_anomalies
from .storage import EnergyStore

DASHBOARD = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<title>WattWatch dashboard</title>
<style>
body{font-family:monospace;background:#0d0618;color:#cfe8ff;margin:24px}
h1{color:#22d3ee}.card{display:inline-block;border:1px solid #ff2a95;border-radius:10px;
padding:10px 18px;margin:6px;background:#160a2e}
.card b{color:#ffd166;font-size:20px}
canvas{background:#160a2e;border:1px solid #3b0f4f;border-radius:10px;width:100%}
</style></head><body>
<h1>WattWatch</h1>
<div id="cards">loading...</div>
<canvas id="chart" width="1000" height="320"></canvas>
<p><a href="/api/export.csv">Download CSV</a> · simulated data · no mains hardware connected</p>
<script>
async function load(){
  const s = await (await fetch('/api/stats')).json();
  document.getElementById('cards').innerHTML =
    '<div class="card">energy<br><b>'+s.total_energy_kwh.toFixed(2)+' kWh</b></div>'+
    '<div class="card">avg power<br><b>'+Math.round(s.avg_power_w)+' W</b></div>'+
    '<div class="card">peak<br><b>'+Math.round(s.peak_power_w)+' W</b></div>'+
    '<div class="card">anomalies<br><b>'+s.anomalies.length+'</b></div>';
  const r = await (await fetch('/api/readings?limit=1440')).json();
  const pts = r.readings.map(x=>x.real_power_w);
  const cv = document.getElementById('chart'), ctx = cv.getContext('2d');
  const max = Math.max(...pts, 1);
  ctx.strokeStyle='#ff2a95'; ctx.beginPath();
  pts.forEach((p,i)=>{ const x=i/(pts.length-1||1)*cv.width, y=cv.height-p/max*(cv.height-16)-6;
    i?ctx.lineTo(x,y):ctx.moveTo(x,y); });
  ctx.stroke();
}
load(); setInterval(load, 15000);
</script></body></html>
"""


def _anomalies_for(store: EnergyStore):
    rows = store.fetch(limit=100000)
    readings = [Reading(ts=r["ts"], voltage=r["voltage_v"], current=r["current_a"],
                        power_factor=r["power_factor"]) for r in rows]
    return detect_anomalies(readings)


class _Handler(BaseHTTPRequestHandler):
    @property
    def store(self) -> EnergyStore:
        return self.server.store  # type: ignore[attr-defined]

    def log_message(self, fmt, *args):  # keep test output quiet
        pass

    def _send(self, code, body, content_type="application/json", extra=None):
        data = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        query = urllib.parse.parse_qs(parsed.query)
        if parsed.path == "/":
            self._send(200, DASHBOARD, "text/html; charset=utf-8")
        elif parsed.path == "/api/readings":
            try:
                limit = int(query.get("limit", ["500"])[0])
                since = float(query["since"][0]) if "since" in query else None
            except ValueError:
                self._send(400, json.dumps({"error": "bad limit/since"}))
                return
            self._send(200, json.dumps({"readings": self.store.fetch(since=since, limit=max(1, min(limit, 100000)))}))
        elif parsed.path == "/api/stats":
            payload = self.store.stats()
            payload["anomalies"] = _anomalies_for(self.store)
            self._send(200, json.dumps(payload))
        elif parsed.path == "/api/export.csv":
            buf = io.StringIO()
            self.store.export_csv(buf)
            self._send(200, buf.getvalue(), "text/csv",
                       {"Content-Disposition": 'attachment; filename="wattwatch.csv"'})
        else:
            self._send(404, json.dumps({"error": "not found"}))

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path != "/api/inject":
            self._send(404, json.dumps({"error": "not found"}))
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            payload = json.loads(self.rfile.read(length) or b"{}")
            reading = Reading(
                ts=float(payload.get("ts", time.time())),
                voltage=float(payload["voltage"]),
                current=float(payload["current"]),
                power_factor=float(payload["power_factor"]),
            )
        except (ValueError, TypeError, KeyError) as exc:
            self._send(400, json.dumps({"error": "invalid reading: %s" % exc}))
            return
        row = self.store.add_reading(reading)
        self._send(201, json.dumps(row))


def make_server(host: str, port: int, store: EnergyStore) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer((host, port), _Handler)
    server.store = store
    return server
