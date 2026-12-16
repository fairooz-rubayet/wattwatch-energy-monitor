"""SQLite-backed history store (thread-safe for the HTTP server)."""
from __future__ import annotations

import csv
import sqlite3
import threading
from typing import List, Optional

from .core import Reading

_SCHEMA = """
CREATE TABLE IF NOT EXISTS readings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    voltage REAL NOT NULL,
    current REAL NOT NULL,
    power_factor REAL NOT NULL,
    real_power_w REAL NOT NULL,
    apparent_power_va REAL NOT NULL,
    energy_kwh REAL NOT NULL
)
"""


class EnergyStore:
    """Stores readings; cumulative energy uses trapezoidal integration."""

    def __init__(self, db_path: str = ":memory:"):
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._lock = threading.Lock()
        with self._lock:
            self._conn.execute(_SCHEMA)
            self._conn.commit()

    def close(self):
        with self._lock:
            self._conn.close()

    def add_reading(self, reading: Reading) -> dict:
        with self._lock:
            row = self._conn.execute(
                "SELECT ts, real_power_w, energy_kwh FROM readings ORDER BY ts DESC, id DESC LIMIT 1"
            ).fetchone()
            if row is None:
                energy = 0.0
            else:
                prev_ts, prev_power, prev_energy = row
                dt = max(0.0, reading.ts - prev_ts)
                energy = prev_energy + 0.5 * (prev_power + reading.real_power) * dt / 3_600_000.0
            cur = self._conn.execute(
                "INSERT INTO readings (ts, voltage, current, power_factor,"
                " real_power_w, apparent_power_va, energy_kwh)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (reading.ts, reading.voltage, reading.current, reading.power_factor,
                 reading.real_power, reading.apparent_power, energy),
            )
            self._conn.commit()
            return self._row_to_dict(cur.lastrowid, reading, energy)

    def add_many(self, readings) -> int:
        for r in readings:
            self.add_reading(r)
        return len(readings)

    @staticmethod
    def _row_to_dict(row_id, reading: Reading, energy: float) -> dict:
        d = reading.to_dict()
        d["id"] = row_id
        d["energy_kwh"] = round(energy, 6)
        return d

    def fetch(self, since: Optional[float] = None, limit: int = 500) -> List[dict]:
        with self._lock:
            if since is None:
                rows = self._conn.execute(
                    "SELECT id, ts, voltage, current, power_factor,"
                    " real_power_w, apparent_power_va, energy_kwh"
                    " FROM readings ORDER BY ts, id DESC LIMIT ?",
                    (limit,),
                ).fetchall()
                rows = list(reversed(rows))
            else:
                rows = self._conn.execute(
                    "SELECT id, ts, voltage, current, power_factor,"
                    " real_power_w, apparent_power_va, energy_kwh"
                    " FROM readings WHERE ts >= ? ORDER BY ts, id LIMIT ?",
                    (since, limit),
                ).fetchall()
        return [self._stored_row_to_dict(r) for r in rows]

    @staticmethod
    def _stored_row_to_dict(row) -> dict:
        rid, ts, v, i, pf, p, s, e = row
        return {"id": rid, "ts": ts, "voltage_v": round(v, 3),
                "current_a": round(i, 4), "power_factor": round(pf, 4),
                "real_power_w": round(p, 2), "apparent_power_va": round(s, 2),
                "energy_kwh": round(e, 6)}

    def stats(self) -> dict:
        with self._lock:
            row = self._conn.execute(
                "SELECT COUNT(*), COALESCE(MAX(energy_kwh), 0),"
                " COALESCE(AVG(real_power_w), 0), COALESCE(MAX(real_power_w), 0),"
                " MIN(ts), MAX(ts) FROM readings"
            ).fetchone()
        count, energy, avg_power, peak, first, last = row
        return {
            "readings": count,
            "total_energy_kwh": round(energy, 4),
            "avg_power_w": round(avg_power, 2),
            "peak_power_w": round(peak, 2),
            "first_ts": first,
            "last_ts": last,
        }

    def export_csv(self, fileobj) -> int:
        with self._lock:
            rows = self._conn.execute(
                "SELECT ts, voltage, current, power_factor, real_power_w,"
                " apparent_power_va, energy_kwh FROM readings ORDER BY ts, id"
            ).fetchall()
        writer = csv.writer(fileobj)
        writer.writerow(["ts", "voltage_v", "current_a", "power_factor",
                         "real_power_w", "apparent_power_va", "energy_kwh"])
        for r in rows:
            writer.writerow(r)
        return len(rows)
