"""Command-line interface: ``wattwatch``.

Usage:
    wattwatch demo
    wattwatch simulate --hours 24 --db wattwatch.db
    wattwatch serve [--host 127.0.0.1] [--port 8000] [--db wattwatch.db]
"""
from __future__ import annotations

import argparse
import io
import sys
import time
from typing import Optional, Sequence

from .core import detect_anomalies, integrate_energy_kwh
from .simulator import HouseholdSimulator
from .storage import EnergyStore


def _seed_demo(store: EnergyStore, hours: float = 24.0, seed: int = 2077) -> int:
    interval = 60.0
    steps = int(hours * 3600 / interval)
    start = time.time() - steps * interval
    readings = HouseholdSimulator(seed=seed).generate(start, steps, interval)
    return store.add_many(readings)


def _cmd_demo() -> int:
    print("wattwatch demo (simulated household load, 24 h at 60 s steps)")
    print("-" * 64)
    store = EnergyStore(":memory:")
    readings = HouseholdSimulator(seed=2077).generate(1_700_000_000.0, 1440, 60.0)
    store.add_many(readings)
    stats = store.stats()
    anomalies = detect_anomalies(readings)
    energy = integrate_energy_kwh(readings)
    print("readings:        %d" % stats["readings"])
    print("total energy:    %.3f kWh (trapezoidal integral: %.3f kWh)"
          % (stats["total_energy_kwh"], energy))
    print("average power:   %.1f W" % stats["avg_power_w"])
    print("peak power:      %.1f W" % stats["peak_power_w"])
    print("anomalies:       %d detected" % len(anomalies))
    for a in anomalies[:3]:
        print("  ts=%d power=%.0f W baseline=%.0f W z=%.1f"
              % (a["ts"], a["real_power_w"], a["baseline_w"], a["z_score"] or -1))
    buf = io.StringIO()
    store.export_csv(buf)
    csv_lines = buf.getvalue().splitlines()
    print("CSV export:      %d lines, header: %s" % (len(csv_lines), csv_lines[0]))
    assert stats["readings"] == 1440
    assert abs(stats["total_energy_kwh"] - energy) < 0.01
    print("demo OK")
    return 0


def _cmd_simulate(args) -> int:
    store = EnergyStore(args.db)
    try:
        n = _seed_demo(store, hours=args.hours, seed=args.seed)
        print("seeded %d readings into %s" % (n, args.db))
        print("stats: %s" % store.stats())
    finally:
        store.close()
    return 0


def _cmd_serve(args) -> int:
    from .server import make_server

    store = EnergyStore(args.db)
    if store.stats()["readings"] == 0:
        n = _seed_demo(store, hours=24.0, seed=args.seed)
        print("seeded %d simulated readings" % n)
    server = make_server(args.host, args.port, store)
    print("WattWatch dashboard: http://%s:%d/" % (args.host, server.server_address[1]))
    print("API: /api/stats /api/readings /api/export.csv · Ctrl-C to stop")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")
    finally:
        server.server_close()
        store.close()
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="wattwatch", description="Smart energy monitor (simulated data)")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("demo", help="24 h simulated day: stats, anomalies, CSV")

    p_sim = sub.add_parser("simulate", help="seed a SQLite database with simulated readings")
    p_sim.add_argument("--hours", type=float, default=24.0)
    p_sim.add_argument("--db", default="wattwatch.db")
    p_sim.add_argument("--seed", type=int, default=2077)

    p_serve = sub.add_parser("serve", help="run the dashboard + JSON API server")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8000)
    p_serve.add_argument("--db", default="wattwatch.db")
    p_serve.add_argument("--seed", type=int, default=2077)
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "demo":
        return _cmd_demo()
    if args.command == "simulate":
        return _cmd_simulate(args)
    return _cmd_serve(args)


if __name__ == "__main__":
    sys.exit(main())
