# WattWatch

[![CI](https://github.com/fairooz-rubayet/wattwatch-energy-monitor/actions/workflows/ci.yml/badge.svg)](https://github.com/fairooz-rubayet/wattwatch-energy-monitor/actions/workflows/ci.yml)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg)](https://www.python.org/downloads/)
[![C++17](https://img.shields.io/badge/C%2B%2B-17-blue.svg)](cpp/sensor_sim.cpp)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

**WattWatch: a smart energy monitoring platform for simulated electrical-load data.** It models voltage, current and power factor; calculates apparent power, real power and energy; stores history in SQLite; detects abnormal consumption; and serves a live dashboard plus JSON/CSV APIs. A small C++ program simulates the sensor-firmware side.

> **Safety:** WattWatch does **not** measure real mains electricity and must not be connected directly to mains voltage. All readings in this repository are simulated. Any future hardware version must use a properly isolated, low-voltage measurement interface (for example a current transformer and an isolated ADC front end) and certified installation practices.

## Quick start

```bash
git clone https://github.com/fairooz-rubayet/wattwatch-energy-monitor.git
cd wattwatch-energy-monitor
pip install -e ".[test]"   # plain `pip install -e .` skips the test deps

wattwatch demo                                 # 24 h simulated day, printed analysis
wattwatch simulate --hours 24 --db wattwatch.db
wattwatch serve --host 127.0.0.1 --port 8000
# dashboard: http://127.0.0.1:8000/
```

## How it works

```mermaid
flowchart LR
    SIM[HouseholdSimulator<br/>seeded load model] --> CORE[core.py<br/>Vrms, Irms, PF]
    CPP[C++ sensor_sim<br/>JSON lines] --> CORE
    CORE --> STORE[(SQLite EnergyStore<br/>readings + cumulative kWh)]
    STORE --> API[HTTP JSON API<br/>/api/stats /api/readings]
    STORE --> CSV[CSV export]
    STORE --> ANOM[Anomaly detector<br/>rolling z-score]
    API --> DASH[Dashboard<br/>canvas chart]
    CORE -. optional .-> MQTT[paho-mqtt publisher]
```

### Electrical maths

For every sample the code keeps real and apparent power distinct:

- Apparent power: `S = Vrms × Irms` (VA)
- Real power: `P = Vrms × Irms × power_factor` (W)
- Energy: trapezoidal integration of real power over time, converted to kWh

Only real power is integrated into billed/consumed energy.

### Anomaly detection

Each reading is compared with the mean and standard deviation of the preceding window (default 20 samples). A reading is flagged only when both conditions hold:

- absolute deviation exceeds `75 W` (configurable), and
- z-score exceeds `3.5` (configurable).

This catches appliance spikes and drops without alarming on ordinary ±few-watt noise.

## API

| Route | Description |
|---|---|
| `GET /` | Live dashboard (inline HTML/CSS/JS, canvas chart, no CDN required) |
| `GET /api/readings?limit=500&since=<epoch>` | JSON readings in time order |
| `GET /api/stats` | Reading count, total kWh, average/peak power, anomalies |
| `GET /api/export.csv` | Complete history as a CSV download |
| `POST /api/inject` | Add one validated simulated reading: `{"voltage":230,"current":2,"power_factor":0.9,"ts":1234567890}` (`ts` optional) |

The server uses Python's standard-library `ThreadingHTTPServer`, so the core application has **zero runtime dependencies** and runs anywhere Python 3.9+ runs. The JSON routes are deliberately small and FastAPI-style, but this is not an ASGI/FastAPI application; see Limitations.

## Demo output

Captured from `wattwatch demo` (seed 2077, 1,440 one-minute samples):

```text
readings:        1440
total energy:    7.184 kWh (trapezoidal integral: 7.184 kWh)
average power:   299.5 W
peak power:      2465.0 W
anomalies:       97 detected
CSV export:      1441 lines, header: ts,voltage_v,current_a,power_factor,real_power_w,apparent_power_va,energy_kwh
demo OK
```

The simulated day uses an 8.0 kWh-class household profile with morning/evening demand bumps, fridge cycling and stochastic appliance bursts. These are synthetic values for software demonstration, not measurements.

## C++ sensor simulator

```bash
g++ -std=c++17 -O2 -Wall -Wextra -o sensor_sim cpp/sensor_sim.cpp
./sensor_sim 3 2077
```

Example output:

```json
{"minute":0,"voltage_v":228.87,"current_a":0.265,"power_factor":0.891,"real_power_w":54.0,"apparent_power_va":60.7}
```

## Optional MQTT

Install the extra with `pip install -e ".[mqtt]"`. `MqttPublisher` publishes the same JSON row shape used by storage. Without `paho-mqtt` or without a reachable broker it reports disabled and publishing is a no-op; the simulator, store and HTTP API remain fully usable.

## Package layout

```text
src/wattwatch/
├── core.py        # Reading, S/P calculations, energy integration, anomalies
├── simulator.py   # deterministic household-load simulator
├── storage.py     # SQLite history, cumulative kWh, CSV export
├── server.py      # dashboard + JSON API + CSV download
├── mqtt_iface.py  # optional paho-mqtt publisher
└── cli.py         # wattwatch demo|simulate|serve
cpp/sensor_sim.cpp # C++17 simulated sensor-firmware output
```

## Testing

```bash
pip install -e ".[test]"
pytest
```

**27 tests** cover power/energy maths and validation, deterministic simulation ranges, SQLite persistence/statistics/CSV export, a live HTTP server on an ephemeral port (dashboard, JSON APIs, CSV, valid/invalid injection, 404 handling), CLI behaviour, and disabled-MQTT behaviour. CI additionally builds and runs the C++ sensor simulator on Ubuntu.

## Limitations and future improvements

- Simulated data only; no ADC, CT clamp, calibration procedure or physical measurement accuracy is claimed.
- The HTTP server is a development/demo server (stdlib `ThreadingHTTPServer`), not a hardened production ASGI deployment. A FastAPI port is a natural migration path because the route shapes already mirror a small JSON API.
- SQLite is appropriate for a single-host monitor; very high sample rates would need batching/downsampling or a time-series database.
- Anomaly detection is univariate (real power only). Voltage-sag, power-factor and multi-circuit models are future work.
- MQTT publishing is implemented as an optional interface; broker TLS, authentication, QoS policy and retained-message design are deployment-specific and not included.
- The dashboard chart is dependency-free canvas rather than an external chart library, so it works offline.

## License

[MIT](LICENSE)
